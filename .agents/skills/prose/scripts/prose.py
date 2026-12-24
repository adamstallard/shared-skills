#!/usr/bin/env python3
"""prose: list the prose in a commit, mint its trailer, and sign posted text.

Signing takes two calls. The first, given the reader goals, prints the rules
and a pass token, signs nothing and exits 4. The second, with --pass <token>, signs.
Both calls of `check` run the repository's pre-commit hook first, if it has one.

    prose.py start --goals <goals> | --goals-file <file>
        Before writing. Prints the rules and opens the first-write gate, which
        blocks a session's first file write or post until then; issues no
        token.
    prose.py check -F <message file, or - for stdin>
            --goals <goals> | --message-goals-file <file> [--amend]
            [--goals-for <pattern> <goals>]... [--goals-file <file>]
        Before a commit, first call. Lists the prose, each file under its own
        reader goals, and prints the rules and a token. --goals gives the
        goals of the commit message's reader. --goals-file gives each file's
        goals as 'pattern: goal; goal' lines. --message-goals-file gives the
        message's goals in a file instead:
        one or more goals per line, separated by ';', with no 'pattern:'
        prefix. Every changed doc or spec needs goals of its own, or check
        refuses it.
    prose.py check -F <message file, or - for stdin> --pass <token> [--amend]
            [--cold-read <report> [--dispositions <file>]]
        Second call. Prints the Prose: trailer. --amend: before `git commit --amend`.
        When it lists a comment or doc passage with text to read cold and no
        --cold-read is given, it prints a cold-read brief instead, signs
        nothing and exits 5. --cold-read needs --dispositions, which answers
        each of the report's findings and understood lines.
    prose.py sign --goals <goals> | --goals-file <file>
        Before posting, first call. Prints the rules and a token; reads no stdin.
        For start and sign, the goals file holds the same goals --goals
        takes, one or more per line. Unlike check's --goals-file, its lines have no
        'pattern:' prefix, since neither command lists files.
    prose.py sign --pass <token> [--cold-read <report> [--dispositions <file>]] < text > signed
        Second call. Prints stdin's text with a signed footer, or, as check
        does, a cold-read brief on stderr, exiting 5.
    prose.py sign --pass <token> --edits <URL> < text > signed
        The same, for an edit of the body of the issue or pull request at
        URL: the cold read judges only what differs from the body GitHub
        holds, and an edit that only cuts gets none.
    prose.py sign --pass <token> --defer-cold-read < text > signed
        For a pull request body posted between two hand-backs for review
        (see hook-handback): signs with no
        cold read, in a footer that says the cold read is due at the
        hand-back.
    prose.py compact <file> [--paths-from <file|-> [-0]] [-- <path>...]
    prose.py compact <file> --verify [--answers <file>] [--paths-from <file|-> [-0]] [-- <path>...]
    prose.py compact <file> --review
    prose.py compact <file> --reviewed <reply> [--dispositions <file>]
    prose.py compact <file> --abandon
        Compaction: prints the brief a compactor subagent works from and
        exits 4. --verify checks the compacted file against the copy
        `compact <file>` saved, exiting 0 when it passes and 1 when it fails;
        it reads the compactor's answers from the file the brief named, or
        from the one --answers gives. --review prints the brief for a reviewer of each removal and
        rewrite, and exits 4. --reviewed records the review as complete
        once its findings are answered; check refuses to sign a compaction
        without both the --verify and the --reviewed record. --abandon
        discards a compaction started on the file, so the commit gate
        treats it as ordinary again. The files that might refer to the doc,
        for `compact <file>` with no flag and for every --verify, follow --
        or are listed in --paths-from.
    prose.py verify-staged <trailer line>     stdin: the message (the commit script's verifier)
    prose.py verify-commit <sha>              after a commit (the commit hook)
    prose.py verify-post                      stdin: posted text
    prose.py hook-post --host <platform>      the posting hook
    prose.py hook-handback --host <platform>  the hook after each tool call: when the
                                              call handed a pull request back (gh pr
                                              create unless a draft without
                                              reviewers, gh pr ready, gh pr edit
                                              --add-reviewer), prints that the
                                              current-state pass is due: fix any doc
                                              or title that still describes work as
                                              unfinished. When the call created a pull
                                              request whose body has no link line,
                                              says to add link lines
    prose.py hook-gate                        the first-write gate

Standard library only. Changing what is hashed into a trailer or footer (the
staged tree, the message, a post's text) invalidates every signature already
minted.
"""

import argparse
import difflib
import hashlib
import json
import os
import pathlib
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import time
from typing import Callable, NamedTuple, Optional

HERE = pathlib.Path(__file__).resolve().parent
# The shared post reader and command reader live in .agents/lib/gh-shell/
# of the clone; the inquisitor's post hook and spec-check's hand-back hook
# use them too. Only the posting hook (hook-post) and the first-call gate
# (hook-gate) need them. Without them, prose's other commands still run, and
# both hooks block every call that may post (see _may_post) with a message
# saying how to reinstall shared-skills.
GH_SHELL = HERE.parent.parent.parent / "lib" / "gh-shell"
sys.path.insert(0, str(GH_SHELL))
try:
    import gh_shell as READER  # noqa: E402
    import post_reader  # noqa: E402
    from gh_shell import GITHUB_MCP  # noqa: E402
except ImportError:
    READER = post_reader = None
    # Copies of gh_shell.py's GITHUB_MCP and GH_TEXT for _may_post, the only
    # user of GH_TEXT, which runs only here. Keep them in step with
    # gh_shell.py's.
    GITHUB_MCP = re.compile(r"^mcp__(?:(?!__).)*github(?:(?!__).)*__", re.I)
    GH_TEXT = re.compile(r"\bgh(?![\w-])")
# What counts as a hand-back for review, shared with spec-check's hand-back
# hook. Without it, no call is read as a hand-back: a deferred footer is
# accepted on any pull request body post, a hand-back's included, no
# hand-back is blocked for a deferred body, and no current-state pass (the
# reminder to rewrite what still describes work as unfinished) is printed.
try:
    import handbacks  # noqa: E402
except ImportError:
    handbacks = None
# The path this file was run by, with any link in it kept. The commands prose
# prints for its caller to run next name this, not HERE: a caller granted
# permission by path, or told where the skill is, needs the same path back,
# not the clone a link resolves to.
INVOKED = pathlib.Path(os.path.abspath(__file__)).parent / "prose.py"
# How text is decoded from bytes and encoded back for hashing.
TEXT_ERRORS = "surrogateescape"
RULES = HERE.parent / "rules.md"
# The shared commit-trailer library. This file calls its result block and
# its pre-commit runner; the library's commit script calls back into
# verify-staged.sh through its --verified-value option.
LIBRARY = HERE.parent.parent.parent / "lib" / "commit-trailer"
RESULT_BLOCK = LIBRARY / "result-block.sh"
RUN_PRE_COMMIT = LIBRARY / "run-pre-commit.sh"

KEY = "Prose"
MARK = "\u2713"
# Each half of the trailer, `✓ <tree>:<message>`, is this many hex digits.
HALF = 12
# The trailer's value. After a cold read it ends with counts, such as `; cold
# read: 5 findings, 3 fixed, 2 kept; understood: 4 items, 1 fixed, 0 kept`.
# This pattern only splits the counts out; counts_valid accepts them only in
# the forms cold_counts and understood_counts
# print. A value without the understood part is accepted too: commits signed
# before cold readers wrote understood lines carry none.
TRAILER = re.compile(r"✓ (?P<tree>[0-9a-f]{%d}):(?P<message>[0-9a-f]{%d})"
                     r"(?:; cold read: (?P<cold>[^;]*)(?:; understood: (?P<understood>[^;]*))?)?"
                     r"(?:; compacted: (?P<compacted>[^;\n]+))?"
                     r"(?:; verbatim: (?P<verbatim>[^;\n]+))?" % (HALF, HALF))
FOOTER_LENGTH = 6
FOOTER = re.compile(r"^prose ✓ ([0-9a-f]{%d})$" % FOOTER_LENGTH)
# A pull request body signed inside a review round, with its cold read
# deferred to the hand-back. Its hash covers DEFERRED_SALT before the body, so
# cutting the note off by hand leaves a footer that does not match.
DEFERRED_NOTE = "(cold read deferred to the hand-back)"
DEFERRED_FOOTER = re.compile(r"^prose ✓ ([0-9a-f]{%d}) %s$"
                             % (FOOTER_LENGTH, re.escape(DEFERRED_NOTE)))
DEFERRED_SALT = "cold read deferred\n"

# Directories holding other people's docs. Build and output directories are
# left off: a doc in one may have been written in this repository.
VENDORED = {"node_modules", "vendor"}
DOC_SUFFIXES = {".adoc", ".asciidoc", ".markdown", ".md", ".mdx", ".rst"}
DOC_STEMS = {"CHANGELOG", "CONTRIBUTING", "README"}
SPEC_DIRS = {"openspec"}

# A line git reads as a trailer, which it rewrites as `token: value` when it
# adds trailers to that paragraph: `https://x` lands as `https: //x`.
GIT_TRAILER = re.compile(r"^([A-Za-z0-9-]+)[ \t]*:[ \t]*(.*)$")


class Refused(Exception):
    """A condition the caller has to fix; the message says how."""


def compactor():
    """compact.py, imported only by the commands that use it."""
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(HERE))
    import compact
    return compact


def scanner():
    """comment_scan, imported only by the commands that read a diff."""
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(HERE))
    import comment_scan
    return comment_scan


def carrier():
    """carried.py, imported only by the calls that may print a cold-read
    brief or check a report."""
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(HERE))
    import carried
    return carried


def git_env():
    """This process's environment without the variables that change what a
    diff reads, and with GIT_ATTR_NOSYSTEM set, as comment_scan.git_env
    says (its UNSET_ENV is this tuple)."""
    env = {key: value for key, value in os.environ.items()
           if key not in ("GIT_ATTR_SOURCE", "GIT_NO_REPLACE_OBJECTS", "GIT_REPLACE_REF_BASE")}
    env["GIT_ATTR_NOSYSTEM"] = "1"
    return env


def git(args: "list[str]", cwd: Optional[str] = None) -> str:
    """git with the reads pinned the way the commit-trailer library pins them."""
    result = subprocess.run(
        ["git", "-c", "log.showSignature=false", "-c", "trailer.separators=:",
         "-c", "core.quotePath=false", "-c", "i18n.logOutputEncoding=UTF-8"] + args,
        cwd=cwd, capture_output=True, check=False, env=git_env(),
    )
    # Read as bytes and decoded here. Text mode would turn a bare CR into a
    # newline, and line numbers would then drift from git's. surrogateescape
    # keeps each byte that is not UTF-8 distinct, so editing one changes the
    # hash; wherever text is hashed, it is encoded back the same way
    # (TEXT_ERRORS).
    if result.returncode != 0:
        stderr = result.stderr.decode("utf-8", errors="replace").strip()
        raise Refused(f"git {' '.join(args)} failed: {stderr}")
    return result.stdout.decode("utf-8", errors=TEXT_ERRORS)


# ---------------------------------------------------------------------------
# The commit message
# ---------------------------------------------------------------------------

def _clean(text):
    """The message as git's `whitespace` cleanup leaves it.

    Lines starting with `#` are kept, and so signed. `prose check` refuses
    such a line, because git's `strip` cleanup deletes it.
    """
    # ASCII blanks only, as git strips: a line of U+00A0 is not blank to git.
    lines = [line.rstrip(" \t\r") for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    out = []
    for line in lines:
        if not line and (not out or not out[-1]):
            continue
        out.append(line)
    while out and not out[-1]:
        out.pop()
    return out


def _paragraphs(lines):
    paragraphs, current = [], []
    for line in lines:
        if line:
            current.append(line)
        elif current:
            paragraphs.append(current)
            current = []
    if current:
        paragraphs.append(current)
    return paragraphs


# The line prefixes git's trailer parser counts as lines git wrote itself.
# `git cherry-pick -x` writes the second; a message holding it is signed with
# it, but it still decides where git puts the trailers it adds.
GIT_GENERATED = ("Signed-off-by: ", "(cherry picked from commit ")
# The characters git accepts as indenting a trailer's continuation line. git's
# isspace, unlike Python's str.isspace, is ASCII only, and a message line holds
# no CR or LF.
GIT_INDENT = (" ", "\t")


def _is_trailer_block(paragraph):
    """Whether git reads this paragraph as a trailer block, by trailer.c's
    rule: either every line is a trailer or continues one, or at least a
    quarter of the lines are trailers and one of them is a line git
    generates itself (GIT_GENERATED)."""
    trailers = others = continuations = 0
    recognised = False
    for line in reversed(paragraph):
        if line.startswith(GIT_GENERATED):
            trailers, continuations, recognised = trailers + 1, 0, True
        elif GIT_TRAILER.match(line):
            trailers, continuations = trailers + 1, 0
        elif line[:1] in GIT_INDENT:
            continuations += 1
        else:
            others, continuations = others + 1 + continuations, 0
    others += continuations
    return (recognised and trailers * 3 >= others) or bool(trailers and not others)


def _fold_empty_values(lines):
    """The lines of a trailer block as git rewrites them: a `Key:` line with
    no value, followed by an indented line, becomes one line,
    `Key: <that line, unindented>`."""
    out, index = [], 0
    while index < len(lines):
        line = lines[index]
        found = GIT_TRAILER.match(line)
        following = lines[index + 1] if index + 1 < len(lines) else ""
        if found and not found.group(2) and following[:1] in GIT_INDENT:
            value = following.lstrip(" \t")
            out.append(f"{found.group(1)}: {value}")
            index += 2
            continue
        out.append(line)
        index += 1
    return out


def _joined(paragraphs):
    """The paragraphs as one text for hashing.

    When git reads the last paragraph as a trailer block, it is first put in
    the form git rewrites a block into when it adds trailers there: an
    empty-valued line joined with the indented line after it, and each
    trailer-shaped line written `token: value`, with only ASCII blanks
    trimmed. The title is never a trailer block, and git rewrites no other
    paragraph.
    """
    if len(paragraphs) > 1 and _is_trailer_block(paragraphs[-1]):
        last = [GIT_TRAILER.sub(r"\1: \2", line).rstrip(" \t")
                for line in _fold_empty_values(paragraphs[-1])]
        paragraphs = paragraphs[:-1] + [last]
    return "\n\n".join("\n".join(p) for p in paragraphs)


def message_body(text):
    """The message as `prose check` signs it: all of it, normalised for hashing."""
    return _joined(_paragraphs(_clean(text)))


def signed_bodies(text):
    """Each body a committed message may have been signed as.

    git adds trailers only at the end of the message: to its last paragraph
    when that is a trailer block, or as a new paragraph. So the signed text is
    the stored message minus some number of lines from the end of its last
    trailer block. The first body removes none; each next one removes one more
    trailer-shaped line, dropping the paragraph once it is empty.

    The search stops at an indented line: git never wraps the trailers it
    adds, so that line is text someone wrote, and it stays signed. It stops
    at any other line that is not trailer-shaped, and never reaches the title.
    """
    paragraphs = _paragraphs(_clean(text))
    yield _joined(paragraphs)
    if len(paragraphs) < 2 or not _is_trailer_block(paragraphs[-1]):
        return
    head, block = paragraphs[:-1], paragraphs[-1]
    while block and GIT_TRAILER.match(block[-1]):
        block = block[:-1]
        yield _joined(head + [block] if block else head)


# The characters `core.commentChar=auto` may pick.
AUTO_COMMENT_CHARS = "#;@!$%^&|:"


def comment_chars(root=None):
    """The list of prefixes git may treat as starting a comment line: `#`,
    or, when root is given, that repository's core.commentChar."""
    if root is None:
        return ["#"]
    try:
        # git config exits 1 when the key is unset, and git() raises that as
        # Refused.
        value = git(["config", "--get", "core.commentChar"], root).strip("\n")
    except Refused:
        return ["#"]
    # git reads `auto` in any case.
    if value.lower() == "auto":
        return list(AUTO_COMMENT_CHARS)
    return [value] if value else ["#"]


def refuse_comment_lines(text, root=None):
    """Refuse a message with a line starting with a comment character.

    `strip` cleanup deletes such a line, and git puts the trailers it adds
    before a comment line that ends the message. Let through, either would
    leave a stored message that does not hash like the text signed.
    """
    for char in comment_chars(root):
        if any(line.startswith(char) for line in _clean(text)):
            raise Refused(
                f"a line of the message starts with `{char}`, which git may delete or move "
                f"past the trailers, so the signature would not survive the commit. Reword "
                f"it so it does not start with `{char}`."
            )


def _body_hash(body):
    return hashlib.sha256(body.encode("utf-8", TEXT_ERRORS)).hexdigest()[:HALF]


def message_hash(message):
    """The message half of the trailer: the first 12 hex digits of the
    message body's SHA-256."""
    return _body_hash(message_body(message))


def committed_message_matches(message, message_half):
    """Whether a stored message, minus trailers added after the check, hashes
    to message_half."""
    return any(_body_hash(body) == message_half for body in signed_bodies(message))


def snapshot(message, root):
    """The trailer line for the staged tree and this message, without the
    refusals `check` applies first.

    The tree is what `git write-tree` makes of the index now, as the shared
    commit-trailer library's mint-trailer.sh reads it.
    """
    tree = git(["write-tree"], root).strip()
    return f"{KEY}: {MARK} {tree[:HALF]}:{message_hash(message)}"


# ---------------------------------------------------------------------------
# What counts as prose
# ---------------------------------------------------------------------------

def is_doc(path: str) -> bool:
    # Trailing blanks come off first: a reader sees `notes.md ` as a .md file,
    # though pathlib does not.
    pure = pathlib.PurePosixPath(path.rstrip())
    if SPEC_DIRS & set(pure.parts[:-1]):
        return True
    return pure.suffix.lower() in DOC_SUFFIXES or pure.name.split(".")[0].upper() in DOC_STEMS


def _touched(scan, diff):
    """Map each file the diff touches to the line numbers it added.

    `added_lines` covers every file with added lines; the loop adds each
    deleted file, under its old path, with an empty set."""
    touched = scan.added_lines(diff)
    old, in_header = None, False
    for line in diff.split("\n"):
        if line.startswith("diff "):
            old, in_header = None, True
        elif in_header and line.startswith("--- "):
            target = scan.header_path(line[4:])
            old = None if target == "/dev/null" else re.sub(r"^a/", "", target)
        elif in_header and line.startswith("+++ "):
            if scan.header_path(line[4:]) == "/dev/null" and old is not None:
                touched.setdefault(old, set())
        elif line.startswith("@@"):
            in_header = False
    return touched


HUNK = re.compile(r"^@@ -([0-9]+)(?:,([0-9]+))? \+([0-9]+)(?:,([0-9]+))? @@")


def _hunks(scan, diff):
    """{path: (old path, [(old first, old count, new start, new count)])},
    keyed by new path, for each file that diff, a zero-context diff,
    changes, with all of its hunks; the old path is None for an added file. A file
    the diff deletes is left out."""
    found, old, path, in_header = {}, None, None, False
    for line in diff.split("\n"):
        if line.startswith("diff "):
            old, path, in_header = None, None, True
        elif in_header and line.startswith("--- "):
            target = scan.header_path(line[4:])
            old = None if target == "/dev/null" else re.sub(r"^a/", "", target)
        elif in_header and line.startswith("+++ "):
            target = scan.header_path(line[4:])
            path = None if target == "/dev/null" else re.sub(r"^b/", "", target)
        elif line.startswith("@@"):
            in_header = False
            hunk = HUNK.match(line)
            if hunk and path is not None:
                found.setdefault(path, (old, []))[1].append(
                    tuple(int(value) if value is not None else 1 for value in hunk.groups()))
    return found


def _marked(path, text):
    """Whether text holds a prose:verbatim marker, paired or not."""
    if "prose:verbatim" not in text:
        return False
    try:
        return bool(verbatim_blocks(path, text))
    except Refused:
        return True


def _wide_marked(root, path, source):
    """Whether the staged doc at path, or source's, holds a prose:verbatim
    marker line spelled in UTF-16 or UTF-32, which a UTF-8 read of the doc
    does not find.
    A marker in a sentence or in backticks is text, as in any doc."""
    marker = "prose:verbatim"
    try:
        data = subprocess.run(["git", "-c", "core.precomposeUnicode=false", "cat-file", "blob",
                               f":0:{path}" if source is None else f"{source}:{path}"],
                              cwd=root, capture_output=True, check=True, env=git_env()).stdout
    except (OSError, subprocess.CalledProcessError):
        return False
    return any(marker.encode(encoding) in data and
               _marked(path, data.decode(encoding, "replace").lstrip("\ufeff"))
               for encoding in ("utf-32-le", "utf-32-be", "utf-16-le", "utf-16-be"))


def _diff_unset(root, path, source):
    """Whether the staged .gitattributes, or source's, unset `diff` on path,
    as `-diff` and `binary` do. As in verbatim_files, the user's attributes
    file is not read and patterns match case exactly."""
    where = ["--cached"] if source is None else [f"--source={source}"]
    try:
        out = git(["-c", "core.attributesFile=/dev/null", "-c", "core.ignorecase=false",
                   "check-attr"] + where + ["diff", "--", path], root)
    except Refused:
        return False
    return out.rstrip("\n").endswith(": diff: unset")


def _block_deletions(path, hunks, old_text, blocks):
    """(labels, outside, freed) for how the hunks change a doc's old blocks.

    - labels: for each old block the hunks delete a line of, the
      "path:first-last" of every new block that holds one of its remaining
      lines. If lines remain but no new block holds them, the markers were
      removed, and the label is the old block's range with "(removed)". If
      no line remains, the labels are the new blocks the replacing lines fall
      in, or that span where the deleted lines were, else the old block's
      range with "(removed)".
    - outside: whether any deleted line sat outside every old block.
    - freed: the new line numbers of the remaining lines of any old block
      that no new block holds, because markers were deleted or added; they
      are prose now.
    """
    try:
        old_blocks = verbatim_blocks(path, old_text) if "prose:verbatim" in old_text else []
    except Refused:
        old_blocks = []
    gone = {n for first, count, _, _ in hunks for n in range(first, first + count)}

    def new_line(number):
        # Lines after a hunk move by what it added less what it deleted; a
        # hunk that deletes nothing is anchored after its old line.
        return number + sum(added - count for first, count, _, added in hunks
                            if (first + count - 1 if count else first) < number)

    def held(number):
        return [(f, l) for f, l in blocks if f <= number <= l]

    labels, freed = [], set()
    outside = any(not any(f <= n <= l for f, l in old_blocks) for n in gone)
    for first, last in old_blocks:
        left = [new_line(n) for n in range(first, last + 1) if n not in gone]
        loose = {n for n in left if not held(n)}
        freed |= loose
        if not any(first <= n <= last for n in gone):
            continue
        spans = {span for n in left for span in held(n)}
        if not left:
            for start_old, count, start, added in hunks:
                if count and start_old <= last and start_old + count - 1 >= first:
                    spans |= {(f, l) for f, l in blocks
                              if any(f <= n <= l for n in range(start, start + added)) or
                              (not added and f <= start and start + 1 <= l)}
        labels += [f"{path}:{f}-{l}" for f, l in sorted(spans)] or \
            [f"{path}:{first}-{last} (removed)"]
    return labels, outside, freed


def _changed_docs(root: str, base: str,
                  source: Optional[str] = None) -> "dict[str, tuple[bool, bool]]":
    """{path: (deleted, link)} for each doc or spec whose content the staged
    change alters, or, with source, the change from base to that commit.
    link is True when what is staged there is a symlink or a submodule,
    whose one line is a target path or a commit, not prose.

    Read from `--raw`, because the text diff gives no header to a file git
    diffs as binary (UTF-16, a NUL byte, `-diff`), and `--raw` still names
    it. A pure rename or a permission change keeps the blob and is left out;
    a type change, such as a file made a symlink, is kept even when the blob
    is the same. A deleted doc is named by its old path."""
    found = {}
    for old_mode, new_mode, old_blob, new_blob, status, paths in _raw(root, base, source):
        # A mode's first two digits are its kind: 10 a file, 12 a symlink,
        # 16 a submodule.
        if old_blob == new_blob and old_mode[:2] == new_mode[:2]:
            continue
        path = paths[0] if status[:1] == "D" else paths[-1]
        if is_doc(path):
            found[path] = (status[:1] == "D", new_mode in ("120000", "160000"))
    return found


def _attr_tree(root, source):
    """The tree whose .gitattributes a diff of the change reads: the index's,
    or source's. Returns "" when the index cannot be written as a tree; git
    reads an empty attr.tree as the working tree's attributes."""
    try:
        return git(["write-tree"], root).strip() if source is None else f"{source}^{{tree}}"
    except Refused:
        return ""


def _raw(root, base, source=None):
    """Each entry of the `--raw` diff from base to the index, or to source:
    (old mode, new mode, old blob, new blob, status, paths), with two paths
    for a rename or copy, old first."""
    # --ignore-submodules=none as in prose_in's diff: under a config that
    # ignores submodules, a bumped submodule would be missing here and read
    # as a doc.
    raw = git(scanner().DIFF_CONFIG + ["-c", f"attr.tree={_attr_tree(root, source)}",
        "diff", "--raw", "-z", "--no-abbrev", "-M", "-l1000", "--no-relative",
        "--no-color", "--ignore-submodules=none"] + _diff_sides(base, source), root)
    fields = raw.split("\0")
    entries, index = [], 0
    while index < len(fields) and fields[index].startswith(":"):
        old_mode, new_mode, old_blob, new_blob, status = fields[index][1:].split(" ", 4)
        paths = fields[index + 1:index + (3 if status[:1] in "RC" else 2)]
        index += 1 + len(paths)
        entries.append((old_mode, new_mode, old_blob, new_blob, status, paths))
    return entries


def _undeclared(root, base, source, read):
    """{new path: every line number} for each file that base declares
    prose-verbatim and the change no longer does, because it was renamed out
    of a pattern or its .gitattributes line was removed; a file the change
    deletes is left out. Its whole text is prose now and gets the pass. A
    symlink or submodule has no text, so it gets an empty set.

    Only a rename or a changed .gitattributes can end a declaration, so
    nothing else is looked up."""
    entries = _raw(root, base, source)
    moved, modes = {}, {}
    for _, new_mode, _, _, status, paths in entries:
        if status[:1] == "R":
            moved[paths[0]] = paths[1]
        elif status[:1] == "D":
            moved[paths[0]] = None
        modes[paths[-1]] = new_mode
    attributes = [path for *_, paths in entries for path in paths
                  if path.rsplit("/", 1)[-1] == ".gitattributes"]
    if not moved and not attributes:
        return {}
    plain = ["-c", "core.precomposeUnicode=false"]
    try:
        listing = {}
        for entry in git(plain + ["ls-tree", "-r", "-z", base], root).split("\0"):
            if entry:
                info, name = entry.split("\t", 1)
                listing[name] = info.split(" ", 1)[0]
        if not any("prose-verbatim" in git(plain + ["show", f"{base}:{name}"], root)
                   for name in listing if name.rsplit("/", 1)[-1] == ".gitattributes"):
            return {}
    except Refused:
        return {}
    names = sorted(listing) if attributes else \
        [old for old, new in moved.items() if new is not None]
    # Only the files whose declaration changed matter, so .git/info/
    # attributes, which applies to both sides alike, is not refused here.
    was = {moved.get(path, path): path for path in verbatim_files(names, root, base, strict=False)}
    was.pop(None, None)
    found = {}
    for path in sorted(set(was) - verbatim_files(sorted(was), root, source, strict=False)):
        if modes.get(path, listing.get(was[path], ""))[:2] in ("12", "16"):
            found[path] = set()
            continue
        try:
            text = read(path)
        except (OSError, Refused, UnicodeDecodeError):
            continue
        found[path] = set(range(1, text.count("\n") + (not text.endswith("\n")) + 1)) \
            if text else set()
    return found


def _diff_sides(base, source):
    """The arguments that diff base against the index, or against the commit
    source when one is given."""
    return ["--cached", base] if source is None else [base, source]


class Item(NamedTuple):
    """One listed piece of prose: what the listing shows, its note, and the
    file it is in, which is None for the commit message. spans are its
    (first, last) line pairs: each comment block, or each run of a doc's
    added lines, which a doc git diffs as binary has none of."""
    what: str
    note: str
    path: Optional[str]
    deleted: bool = False
    spans: tuple = ()


def _runs(numbers):
    """Sorted line numbers as (first, last) pairs of consecutive runs."""
    runs = []
    for number in sorted(numbers):
        if runs and number == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], number)
        else:
            runs.append((number, number))
    return tuple(runs)


def _combined_entries(root, tree, parents):
    """{path: (deleted, link)} for each path whose staged entry differs from
    every parent's, read from git's combined `--raw`. link: what is staged
    there is a symlink or a submodule. Each record there is one mode per
    parent and then the result's, the blobs in the same order, one status
    letter per parent, and the path; it starts with one colon per parent."""
    # -M as in _combined_touched, and -l1000 as its scan.DIFF gives, so both
    # pair the same files.
    # attr.tree as in _combined_touched: the staged .gitattributes decide.
    raw = git(scanner().DIFF_CONFIG + ["-c", f"attr.tree={tree}",
        "diff", "--cc", "--raw", "-z", "--no-abbrev", "-M", "-l1000", "--no-relative",
        "--no-color", "--ignore-submodules=none", tree] + parents, root)
    fields, found, count = raw.split("\0"), {}, len(parents) + 1
    for index in range(0, len(fields) - 1, 2):
        if not fields[index].startswith("::"):
            break
        meta, path = fields[index].lstrip(":").split(" "), fields[index + 1]
        modes, blobs = meta[:count], meta[count:2 * count]
        # As in _changed_docs: a parent with the same blob and the same kind
        # of entry means the merge took that parent's content unchanged.
        if any(blobs[n] == blobs[-1] and modes[n][:2] == modes[-1][:2]
               for n in range(len(parents))):
            continue
        found[path] = (modes[-1] == "000000", modes[-1] in ("120000", "160000"))
    return found


def merge_changes(scan, root, parents, binary=None, written=None):
    """(touched, entries) for a merge: what _combined_touched maps, and, from
    _combined_entries, each path the merge itself changed. A path both sides
    changed and git merged cleanly differs from every parent, yet the merge
    wrote none of it and `--cc` keeps no hunk of it; so a path counts only
    with a hunk, or when it is binary, deleted, a symlink or a submodule.
    The listing and the compaction trigger both read a merge from here.
    When binary is a set, each path the combined diff shows as binary is
    added to it; when written is a set, each path whose staged blob differs
    from every parent's is added to it."""
    # write-tree fails on an unmerged index; the pre-commit run before this
    # already writes the tree and refuses one, so none reaches here.
    tree = git(["write-tree"], root).strip()
    touched = _combined_touched(scan, root, tree, parents, binary)
    changed = _combined_entries(root, tree, list(parents))
    if written is not None:
        written.update(changed)
    entries = {path: kind for path, kind in changed.items() if path in touched or any(kind)}
    for path in touched:
        entries.setdefault(path, (False, False))
    return touched, entries


def merge_paths(root: str, parents: "list[str]") -> "list[str]":
    """The paths a merge itself changed, as merge_changes finds them,
    deletions left out: the compaction trigger's input for a merge."""
    _, entries = merge_changes(scanner(), root, parents)
    return sorted(path for path, (deleted, _) in entries.items() if not deleted)


def _combined_touched(scan, root, tree, parents, binary=None):
    """_touched for a merge: each file git's combined diff (`--cc`) shows a
    hunk of, or calls binary, mapped to the staged lines it shows as added:
    those missing from at least one parent, in the hunks `--cc` keeps. `--cc`
    drops each hunk where the result takes one parent's version unchanged,
    so what is left is the text the merge resolved or wrote.

    Read with git's default 3 lines of context, as `git show` prints a
    merge, so the listing matches it. Context joins nearby changes into one
    hunk, which is how a resolution taking one side's line and the other
    side's line a few lines on counts as the merge's own. With context,
    every line of a kept hunk is printed, so counting from the hunk's start
    numbers each one."""
    # scan.DIFF pins git's defaults, so the hunks match `git show` on a
    # machine with no config; the later --unified=3 replaces its --unified=0. -M pairs
    # a rename a branch made with the other branch's edits to the old path,
    # as the merge did.
    # attr.tree reads the staged .gitattributes, so a working-tree-only
    # `-diff` does not change what the merge shows.
    diff = git(scan.DIFF_CONFIG + ["-c", f"attr.tree={tree}"] + scan.DIFF[len(scan.DIFF_CONFIG):]
               + ["--unified=3", "--cc", "--submodule=short", "-M", tree]
               + list(parents), root)
    width = len(parents)
    header = re.compile(r"^@{%d} (?:-[0-9,]+ ){%d}\+([0-9]+)" % (width + 1, width))
    touched, path, in_header, line_number = {}, None, False, 0
    for line in diff.split("\n"):
        if line.startswith("diff --cc "):
            # The combined header names the path once, with no a/ or b/.
            path, in_header = scan.unquote_path(line[len("diff --cc "):]), True
            continue
        found = header.match(line)
        if in_header and not found:
            if line.startswith("Binary files "):
                touched.setdefault(path, set())
                if binary is not None:
                    binary.add(path)
            continue
        if found:
            in_header, line_number = False, int(found.group(1))
            touched.setdefault(path, set())
            continue
        # A result line is its prefix, one column per parent, then its text;
        # a `+` in the prefix means some parent lacks it. Three kinds of line
        # are skipped without counting: a line lost from some parent (a `-`
        # in the prefix), which is not in the result; a `\ No newline`
        # marker; and the empty string after the diff's last newline.
        if len(line) < width or line.startswith("\\") or "-" in line[:width]:
            continue
        if "+" in line[:width]:
            touched[path].add(line_number)
        line_number += 1
    return touched


# Text a repository keeps exactly as written. `prose-verbatim` in
# .gitattributes declares whole files; a marker pair inside a doc declares a
# block. Verbatim text gets no rewrite and no cold read, and the trailer
# counts what a commit skipped.
ATTR_VERBATIM = "prose-verbatim"
# A marker line holds the marker and nothing else but comment punctuation, so
# `<!-- prose:verbatim begin -->`, `# prose:verbatim end` and `.. prose:verbatim
# begin` all count, while a sentence or a backticked mention does not.
VERBATIM_MARKER = re.compile(r"^[^\w`]*prose:verbatim (begin|end)[^\w`]*$")


class Verbatim:
    """What a check skipped as verbatim: the files declared in .gitattributes
    and the marked blocks the change touches, each as "path" or
    "path:first-last"."""

    def __init__(self):
        self.files, self.blocks = [], []

    def trailer(self):
        """The trailer's `; verbatim: ...` part, or "" when nothing was skipped."""
        return verbatim_part(len(self.files), len(self.blocks))


def verbatim_part(files, blocks):
    """The trailer part for this many skipped files and blocks, or ""."""
    parts = []
    if files:
        parts.append(f"{files} file{'' if files == 1 else 's'}")
    if blocks:
        parts.append(f"{blocks} block{'' if blocks == 1 else 's'}")
    return "; verbatim: " + ", ".join(parts) if parts else ""


def verbatim_valid(value):
    """Whether value, the counts after a trailer's `; verbatim: `, are in the
    one form verbatim_part prints."""
    found = re.fullmatch(r"(?:([0-9]+) files?)?(?:, )?(?:([0-9]+) blocks?)?", value)
    if not found or not any(found.groups()):
        return False
    files, blocks = (int(group) if group else 0 for group in found.groups())
    return (bool(found.group(1)) == bool(files) and bool(found.group(2)) == bool(blocks)
            and value == verbatim_part(files, blocks)[len("; verbatim: "):])


def verbatim_mismatch(value, verbatim):
    """The refusal reason, starting `tree:`, when a trailer's verbatim
    counts differ from those recomputed from git; None when they agree.
    value is the trailer's counts, None when it has no verbatim part;
    verbatim is the recomputed Verbatim."""
    given = f"; verbatim: {value}" if value is not None else ""
    if given == verbatim.trailer():
        return None
    said = value or "nothing"
    found = verbatim.trailer()[len("; verbatim: "):] or "nothing"
    return (f"tree: the {KEY}: trailer says verbatim text skipped was {said}, and the change "
            f"skips {found}; the trailer's counts did not come from `prose check` on this "
            f"change")


def verbatim_part_valid(value):
    """Whether the verbatim part of a parsed trailer is acceptable: absent
    (None), or in the form verbatim_valid accepts."""
    return value is None or verbatim_valid(value)


def verbatim_files(paths, root, source=None, strict=True):
    """The paths of `paths`, relative to the top of the repository, that the
    staged .gitattributes files set `prose-verbatim` on, or, with source,
    the .gitattributes files of that commit. Only tracked .gitattributes
    files declare:
    the user's and the system's attributes files are not read, and a
    declaration in $GIT_DIR/info/attributes, which git cannot be told to
    skip, is refused. Outside a repository, or when git fails, none; with
    source, which only the verifiers pass, such a failure is refused.
    strict=False skips the refusal of any line in info/attributes, for a
    caller comparing two sides it applies to alike."""
    if not paths:
        return set()
    try:
        top = git(["rev-parse", "--show-toplevel"], root).rstrip("\n")
    except Refused:
        if source is not None:
            raise
        return set()
    local = pathlib.Path(top) / git(["rev-parse", "--git-path", "info/attributes"],
                                    top).rstrip("\n")
    try:
        local_lines = [line.strip() for line in
                       local.read_text(encoding="utf-8", errors="replace").split("\n")]
    except OSError:
        local_lines = []
    if any(ATTR_VERBATIM in line for line in local_lines):
        raise Refused(f"{local} mentions {ATTR_VERBATIM}, but only a committed .gitattributes "
                      f"declares verbatim text, so a reviewer sees it; move the line there")
    where = ["--cached"] if source is None else [f"--source={source}"]
    try:
        # Paths are relative to the top, so git runs there; git_env sets
        # GIT_ATTR_NOSYSTEM, the user's attributes file is pointed away, and
        # patterns match case exactly on every machine.
        result = subprocess.run(
            ["git", "-c", "core.attributesFile=/dev/null", "-c", "core.ignorecase=false",
             "check-attr"] + where + ["-z", "--stdin", ATTR_VERBATIM],
            cwd=top, input=("\0".join(paths) + "\0").encode("utf-8", "surrogateescape"),
            capture_output=True, check=False, env=git_env())
    except OSError as error:
        if source is not None:
            raise Refused(f"git check-attr could not run: {error}")
        return set()
    if result.returncode != 0:
        # Reading a commit's attributes is for a verifier, which must not
        # take a failure for "nothing declared"; --source needs git 2.40.
        if source is not None:
            raise Refused("git check-attr --source failed: "
                          + result.stderr.decode("utf-8", "replace").strip())
        return set()
    fields = result.stdout.decode("utf-8", "surrogateescape").split("\0")
    found = {fields[i] for i in range(0, len(fields) - 2, 3) if fields[i + 2] == "set"}
    # info/attributes can apply a macro the committed .gitattributes
    # defines, and git cannot be told to skip that file, so with any line in
    # it a declaration may not be the committed one.
    if strict and found and any(line and not line.startswith("#") for line in local_lines):
        raise Refused(f"{local} sets attributes, so prose cannot tell whether "
                      f"{', '.join(sorted(found))} is declared verbatim by a committed "
                      f".gitattributes; empty that file, or move its lines to .gitattributes")
    return found


def verbatim_blocks(path, text):
    """[(first, last)] 1-based line pairs of the marked blocks in a doc's
    text, each from its begin marker to its end marker. A marker inside a
    code fence is text, so docs about the markers can show them. Refused for
    a begin with no end, a nested begin, or an end with no begin."""
    lines = text.split("\n")
    blocks, begin = [], None
    # Fences are read as compact.py reads them, indented and longer ones
    # included, so prose and compaction agree on which lines are code. A
    # CRLF doc's lines end in a CR, which a closing fence must not hold.
    bare = [line[:-1] if line.endswith("\r") else line for line in lines]
    for number, (line, fenced) in enumerate(zip(lines, compactor()._fenced(bare)), start=1):
        found = None if fenced else VERBATIM_MARKER.match(line.strip())
        if not found:
            continue
        if found.group(1) == "begin":
            if begin is not None:
                raise Refused(f"{path}:{number}: a prose:verbatim begin inside the block "
                              f"opened at line {begin}; blocks do not nest")
            begin = number
        elif begin is None:
            raise Refused(f"{path}:{number}: a prose:verbatim end with no begin before it")
        else:
            blocks.append((begin, number))
            begin = None
    if begin is not None:
        raise Refused(f"{path}:{begin}: a prose:verbatim begin with no end after it")
    return blocks


def refuse_delta_markers(root: str, parents: "list[str]") -> None:
    """Refused when the commit changes a delta spec of an open change, and that
    delta spec holds a prose:verbatim marker line outside a code fence."""
    if len(parents) > 1:
        paths = merge_paths(root, parents)
    else:
        docs = _changed_docs(root, parents[0] if parents else _empty_tree(root))
        paths = [path for path, (deleted, link) in docs.items() if not deleted and not link]
    for path in sorted(paths):
        if not carrier().is_open_delta(path):
            continue
        lines = [line.removesuffix("\r") for line in read_staged(path, root).split("\n")]
        for number, (line, fenced) in enumerate(zip(lines, compactor()._fenced(lines)), start=1):
            if not fenced and VERBATIM_MARKER.match(line.strip()):
                raise Refused(f"{path}:{number}: a prose:verbatim marker in an open change's delta "
                              "spec; archiving the change would copy the line into the spec in "
                              "force, so remove it")


def mask_verbatim(path: str, text: str) -> str:
    """text with each marked block's lines blanked, so what a cold reader is
    shown never holds verbatim text and every line keeps its number. Only a
    doc has blocks."""
    if not is_doc(path) or "prose:verbatim" not in text:
        return text
    lines = text.split("\n")
    for first, last in verbatim_blocks(path, text):
        for number in range(first, last + 1):
            lines[number - 1] = ""
    return "\n".join(lines)


# The label the listing shows beside the item holding a YAML file's prose
# strings, those comment_scan.yaml_prose finds. cold_items and _goals_source
# tell such an item by it.
STRING_NOTE = "prose strings"


def prose_in(root, parents, read: Callable[[str], str], verbatim=None, source=None,
             comments=True):
    """([Item], [flag lines]) for the prose the staged change touches.

    The prose the pass covers: the message, each doc
    or spec file the diff touches, one item per code file for the comments
    the diff adds to or edits, and one per YAML file for the prose strings it
    adds to or edits. The flags are history-language warnings on those
    comments and strings. parents are the commit's parents: with none, the
    change is diffed against the empty tree; with one, against that parent;
    with two or more, a merge, only what git's combined diff shows the merge
    changed is listed.

    Verbatim text is left out: a file `.gitattributes` sets `prose-verbatim`
    on, and a doc's marked blocks. When a Verbatim is passed, it is filled
    with the files and the touched blocks skipped.

    With source, a commit with at most one parent, the change is that
    commit's instead of the staged one, read reads the commit's files, and
    .gitattributes is read from it. comments=False lists no code comments or
    YAML strings, for a caller that needs only the Verbatim.
    """
    scan = scanner()
    items, flags = [Item("commit message", "", None)], []
    verbatim = Verbatim() if verbatim is None else verbatim
    # A merge's hunks are not read for blocks: the combined diff has no one
    # old side to map them to.
    hunks_of, base, merge_binary, merge_written = {}, None, set(), set()
    if len(parents) > 1:
        if source is not None:
            raise Refused("prose_in reads a merge only from the index")
        touched, entries = merge_changes(scan, root, parents, merge_binary, merge_written)
        docs = {path: kind for path, kind in entries.items() if is_doc(path)}
    else:
        # This module's git(), not the scanner's: its surrogateescape decoding
        # keeps a path that is not UTF-8 usable by `read`. -M finds renames
        # whatever the user's config, so a pure rename lists nothing.
        # --submodule=short shows a submodule as one line; at a code-looking
        # path it is listed as "could not be read".
        base = parents[0] if parents else _empty_tree(root)
        # The diff reads the attributes the change itself holds, staged or
        # committed, as verbatim_files reads them: a `-diff` in the working
        # tree alone must not decide which file is binary, nor hide a hunk
        # from a verifier. _raw reads the same tree, so renames pair alike.
        diff = git(scan.DIFF_CONFIG + ["-c", f"attr.tree={_attr_tree(root, source)}"]
                   + scan.DIFF[len(scan.DIFF_CONFIG):] + ["-M", "--submodule=short"]
                   + _diff_sides(base, source), root)
        touched = _touched(scan, diff)
        hunks_of = _hunks(scan, diff)
        docs = _changed_docs(root, base, source)
        if parents:
            for path, lines in _undeclared(root, base, source, read).items():
                touched[path] = touched.get(path, set()) | lines
    for path in docs:
        touched.setdefault(path, set())
    declared = verbatim_files(sorted(touched), root, source)
    for path, lines in sorted(touched.items()):
        parts = set(pathlib.PurePosixPath(path).parts)
        doc = is_doc(path)
        # A doc is skipped only in a vendored directory; code is skipped in
        # any of the scanner's SKIP_DIRS, build output included.
        if parts & (VENDORED if doc else scan.SKIP_DIRS):
            continue
        if path in declared:
            # Declared verbatim: no item, so no goals and no cold read. A
            # deleted file is not counted, since nothing of it is left to
            # skip. A code file with no added lines, such as a mode change,
            # is not counted either; a doc is counted whatever changed.
            if not docs.get(path, (False, False))[0] and (doc or lines):
                verbatim.files.append(path)
            continue
        if doc:
            deleted, link = docs.get(path, (False, False))
            text = ""
            # Read even when the change only deletes lines, so markers it
            # left unpaired are refused now, not at the doc's next edit.
            if not deleted and not link:
                try:
                    text = read(path)
                except (OSError, Refused, UnicodeDecodeError):
                    pass
            # Markers in a doc git diffs as binary are refused: no hunk says
            # which block a change touched. A doc is binary when the staged or
            # committed .gitattributes unset `diff`; when it holds a NUL byte,
            # as UTF-16 and UTF-32 do, even where git diffs it as text; and
            # when the diff shows no hunk of a changed doc, or a merge's diff
            # calls it binary. A doc whose text did not read is checked for
            # wide markers as well.
            wide = "\0" in text or not text
            # A merge that took one parent's blob, with another's mode, wrote
            # no content, so it is not refused, as a one-parent mode change
            # is not.
            if path in docs and not deleted and not link and \
                    (len(parents) < 2 or path in merge_written) and \
                    (_marked(path, text) or wide and _wide_marked(root, path, source)) and \
                    (wide or base is not None and path not in hunks_of
                     or path in merge_binary or _diff_unset(root, path, source)):
                raise Refused(f"{path}: git diffs this doc as binary (-diff, binary or a NUL "
                              "byte), so prose cannot tell which verbatim block a change "
                              "touches; remove its prose:verbatim markers, or declare the "
                              "whole file prose-verbatim in .gitattributes")
            old_path, hunks = hunks_of.get(path, (None, []))
            old_text = ""
            if base is not None and hunks and old_path is not None:
                try:
                    old_text = git(["-c", "core.precomposeUnicode=false", "show",
                                    f"{base}:{old_path}"], root)
                except Refused:
                    pass
            if "prose:verbatim" in text or "prose:verbatim" in old_text:
                blocks = verbatim_blocks(path, text) if "prose:verbatim" in text else []
                # A block the change touches, by a line added or deleted in it
                # or on its markers, is counted once. Lines added in a block or
                # deleted from one get no pass; text no block holds now does.
                labels = [f"{path}:{first}-{last}" for first, last in blocks
                          if any(first <= number <= last for number in lines)]
                gone, outside, freed = _block_deletions(path, hunks, old_text, blocks)
                for label in dict.fromkeys(labels + gone):
                    verbatim.blocks.append(label)
                kept = {n for n in lines if not any(f <= n <= l for f, l in blocks)} | freed
                if (lines or hunks) and not kept and not outside:
                    continue
                lines = kept
            # A symlink or submodule has no passage to read cold.
            items.append(Item(path, "changed", path, deleted, () if link else _runs(lines)))
            continue
        if not comments or not scan.scannable(path) or not lines:
            continue
        try:
            code = read(path)
        except (OSError, Refused, UnicodeDecodeError):
            items.append(Item(path, "could not be read", path))
            continue
        # git does not treat a bare CR as a line end. Without this replacement,
        # comments_in would, and every later line number would drift from the
        # diff's.
        code = re.sub(r"\r(?!\n)", " ", code)
        found_comments = scan.comments_touching(path, code, lines)
        if found_comments is None:
            items.append(Item(path, "did not parse", path))
            continue
        # A YAML file's prose strings are an item of their own beside its
        # comments, since their reader is whoever the file's tool shows them
        # to, not someone changing the file.
        for found, note in ((found_comments, "comment"),
                            (scan.prose_strings_touching(path, code, lines), STRING_NOTE)):
            if not found:
                continue
            spans = [f"{c.start}" if c.start == c.end else f"{c.start}-{c.end}" for c in found]
            items.append(Item(f"{path}:{','.join(spans)}", note, path,
                              spans=tuple((c.start, c.end) for c in found)))
            for comment in found:
                for flag in scan.history_notes(comment,
                                               scan.mask_examples(scan.strip_markers(comment))):
                    flags.append(f"{path}:{flag.line}  {flag.headline}")
    return items, flags


# The sections rules.md must have, in this order, each matched against the
# start of its `## ` heading. The rules section holds `### <n>. <title>`
# subsections.
RULE_SECTIONS = ("Scope", "The pass", "The rules", "How agents cheat")
RULES_IN_FULL = 10


def _fenced_lines(lines):
    """[bool] of the same length as lines: whether each line sits inside a
    ``` or ~~~ fence, the opening and closing marker lines counted as inside.
    A line starting with a marker opens one; only that same marker closes it,
    so a ~~~ line inside a ``` fence is content, not a close."""
    states, fence = [], None
    for line in lines:
        marker = "```" if line.startswith("```") else "~~~" if line.startswith("~~~") else None
        if fence:
            states.append(True)
            if marker == fence:
                fence = None
        elif marker:
            states.append(True)
            fence = marker
        else:
            states.append(False)
    return states


def read_rules():
    """rules.md as (preamble, heading, rules, cheats): the text before the
    rules section, that section's heading line, the rules as (number, title,
    text), and the cheat-list section.

    Split by headings; a line inside a ``` or ~~~ fence is always content,
    never a heading. Refuses when the file is not UTF-8, when a section is
    missing, extra or out of order, or when the rules are not numbered 1, 2,
    3 and so on. A rules file the check cannot print in full must stop the
    check, not let it silently print less than the file holds.
    """
    try:
        text = RULES.read_text(encoding="utf-8")
    except OSError as error:
        raise Refused(f"the rules file is missing ({RULES}): {error.strerror or error}")
    except UnicodeDecodeError as error:
        raise Refused(f"the rules file is not valid UTF-8 ({RULES}): {error}")
    # The first "section" is the title and principle, before any `## `.
    lines = text.split("\n")
    sections = [["", []]]
    for line, fenced in zip(lines, _fenced_lines(lines)):
        if not fenced and line.startswith("## "):
            sections.append([line[3:].strip(), [line]])
        else:
            sections[-1][1].append(line)
    names = [name for name, _ in sections[1:]]
    title_lines = sections[0][1]
    if not any(l.startswith("# ") for l, fenced in zip(title_lines, _fenced_lines(title_lines))
               if not fenced) \
            or len(names) != len(RULE_SECTIONS) \
            or not all(name.startswith(want) for name, want in zip(names, RULE_SECTIONS)):
        raise Refused(f"{RULES} must have a title and principle, then exactly the sections "
                      + ", ".join(f"'## {want}'" for want in RULE_SECTIONS) + ", in that order, "
                      "each once, and no other '## ' section")
    rules_at, cheats_at = 3, 4
    preamble = "\n".join(line for _, lines in sections[:rules_at] for line in lines).strip("\n")
    rule_lines = sections[rules_at][1][1:]
    rules, rule = [], None
    for line, fenced in zip(rule_lines, _fenced_lines(rule_lines)):
        heading = None if fenced else re.match(r"^### (\d+)\. (\S.*?)\s*$", line)
        if heading:
            rule = [int(heading.group(1)), heading.group(2).strip(), [line]]
            rules.append(rule)
        elif not fenced and line.startswith("#"):
            raise Refused(f"{RULES}: unexpected heading in the rules section: {line}")
        elif rule is not None:
            rule[2].append(line)
        elif line.strip():
            raise Refused(f"{RULES}: text before the first rule ('### 1. …') in the rules "
                          f"section: {line}")
    if [r[0] for r in rules] != list(range(1, len(rules) + 1)) or len(rules) < RULES_IN_FULL:
        raise Refused(f"{RULES}: the rules must be '### 1. …', '### 2. …' and so on, "
                      f"at least {RULES_IN_FULL} of them")
    cheats = "\n".join(sections[cheats_at][1]).strip("\n")
    heading = sections[rules_at][1][0]
    return preamble, heading, [(n, title, "\n".join(lines).strip("\n")) for n, title, lines in rules], cheats


def print_rules(stream=None):
    """The rules as the first call prints them: everything up to the rules in
    full, rules 1 to RULES_IN_FULL in full, the rest as one-line checklist
    items, then the cheat list."""
    preamble, heading, rules, cheats = read_rules()
    print(preamble, file=stream)
    print("\n" + heading + "\n", file=stream)
    for number, title, text in rules[:RULES_IN_FULL]:
        print(text + "\n", file=stream)
    print("Also check each of these:\n", file=stream)
    for number, title, _ in rules[RULES_IN_FULL:]:
        print(f"  [ ] {number}. {title}", file=stream)
    print("\n" + cheats, file=stream)


# ---------------------------------------------------------------------------
# check / verify-commit
# ---------------------------------------------------------------------------

def _empty_tree(root: str) -> str:
    return git(["hash-object", "-t", "tree", "/dev/null"], root).strip()


def _revision(spec: str, root: str) -> Optional[str]:
    """The commit spec names, or None when there is none (an unborn branch,
    the parent of a root commit)."""
    try:
        return git(["rev-parse", "--verify", "-q", f"{spec}^{{commit}}"], root).strip() or None
    except Refused:
        return None


def refuse_non_utf8_commit_encoding(root):
    """Refuse when commits here are stored in an encoding other than UTF-8.

    git stores the message's UTF-8 bytes under that encoding's label, and
    reading the commit converts them from it: the trailer's `✓` and any other
    non-ASCII text read back as different characters, so the commit hook
    cannot verify the commit.
    """
    try:
        value = git(["config", "--get", "i18n.commitEncoding"], root).strip()
    except Refused:
        return
    if value and value.lower() not in ("utf-8", "utf8"):
        raise Refused(
            f"i18n.commitEncoding is {value}; git labels the commit with it, and the message "
            f"then reads back as other text, so its signature would not survive. Unset it or "
            f"set it to UTF-8."
        )


def _is_noncharacter(cp):
    """Whether git's UTF-8 check rejects this code point, though Python accepts it."""
    return (cp & 0xFFFE) == 0xFFFE or 0xFDD0 <= cp <= 0xFDEF


def refuse_non_utf8_message(message):
    """Refuse a message holding bytes that are not UTF-8, or a noncharacter.

    git reads either as Latin-1 and rewrites it as UTF-8 when it stores the
    commit, so the stored message does not hash like the text checked.
    """
    try:
        message.encode("utf-8")
    except UnicodeEncodeError:
        raise Refused(
            "the commit message is not valid UTF-8; git rewrites it when it stores the "
            "commit, so its signature would not survive. Save it as UTF-8."
        )
    for char in message:
        if _is_noncharacter(ord(char)):
            raise Refused(
                f"the commit message holds the Unicode noncharacter U+{ord(char):04X}, which "
                f"git rewrites when it stores the commit, so the signature would not survive. "
                f"Remove it."
            )


def refuse_configured_trailers(root):
    """Refuse any trailer.* setting except trailer.separators set to `:`.

    Any other setting can make git commit --trailer rewrite the message
    after the check: other separators turn `Fixes #12` into `Fixes: 12`,
    `.key` renames tokens, `.command` adds trailers, `ifexists` deletes a
    line whose token prefixes an added one, and `where` moves the added
    trailers above an indented line.
    """
    # Read trailer.separators with plain git, not git() above, which pins it
    # and would hide the user's setting. It is judged by the value git
    # actually uses, so a global value the repository overrides with `:`
    # passes. Any other trailer.* key is refused if it is set at all, in any
    # scope.
    separators = subprocess.run(["git", "config", "--get", "trailer.separators"],
                                cwd=root, capture_output=True, check=False)
    if separators.returncode == 0:
        value = separators.stdout.decode("utf-8", errors="replace").rstrip("\n")
        if value != ":":
            raise Refused(
                f"trailer.separators is set to {value!r}; git commit --trailer then rewrites "
                f"the message after the check, so the signature would not survive. Unset it."
            )
    result = subprocess.run(["git", "config", "--get-regexp", r"^trailer\."],
                            cwd=root, capture_output=True, check=False)
    if result.returncode != 0:
        return
    for line in result.stdout.decode("utf-8", errors="replace").splitlines():
        name, _, value = line.partition(" ")
        if name == "trailer.separators":
            continue
        raise Refused(
            f"{name} is set to {value!r}; git commit --trailer then rewrites the message "
            f"after the check, so the signature would not survive. Unset it."
        )


def refuse_bare_cr(message):
    """Refuse a CR that does not end a line.

    git keeps it inside the line and trims it off a trailer's value, while
    the signature reads it as a line break, so the two stop agreeing. A CR
    followed only by line ends is trimmed by both, so it is allowed.
    """
    if re.search(r"\r(?!\n)(?=[\s\S]*[^\r\n])", message):
        raise Refused(
            "the commit message holds a carriage return that does not end a line; git "
            "reads it differently from the signature, so the signature would not survive. "
            "Remove it."
        )


def run_pre_commit(root, signing):
    """Run the repository's pre-commit hook through the shared library, so a
    formatter rewrites the staged files before they are listed or signed.

    The library records a pass, so the commit script that follows does not
    run the hook again on the same state. With no hook, nothing runs and
    nothing is printed.
    """
    if not RUN_PRE_COMMIT.is_file():
        raise Refused(
            f"the shared commit-trailer library has no run-pre-commit.sh (expected "
            f"{RUN_PRE_COMMIT}); update the shared-skills clone prose is installed from"
        )
    sys.stdout.flush()
    sys.stderr.flush()
    # The hook's output and the library's reasons go to stderr as they are
    # written; stdout carries only the one word.
    result = subprocess.run(["sh", str(RUN_PRE_COMMIT)], cwd=root, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, check=False)
    # Not always the hook's fault: an unmerged index fails here too.
    if result.returncode != 0:
        raise Refused("run-pre-commit.sh refused, for the reason above; nothing was signed. "
                      "Fix the cause, restage, and run this call again")
    if result.stdout.decode("utf-8", errors="replace").strip() == "changed":
        what = ("the trailer signs the files as it left them" if signing
                else "the prose below is read from the files as it left them")
        print(f"prose: the pre-commit hook changed the staged files; {what}", file=sys.stderr)


def merge_heads(root):
    """The commits a merge in progress brings in, one per line of MERGE_HEAD
    (several for an octopus); [] when no merge is in progress."""
    path = os.path.join(root, git(["rev-parse", "--git-path", "MERGE_HEAD"], root).rstrip("\n"))
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            names = handle.read().split()
    except FileNotFoundError:
        return []
    heads = [_revision(name, root) for name in names]
    if None in heads:
        raise Refused(f"MERGE_HEAD names a commit git cannot find ({path}); finish or abort "
                      f"the merge, then run this call again")
    return heads


def commit_parents(root, amend=False):
    """The parents the commit will have: HEAD and any merge in progress's
    heads, or with amend HEAD's own parents, since `git commit --amend`
    replaces HEAD. [] before the first commit, or to amend a root commit."""
    if amend:
        if _revision("HEAD", root) is None:
            raise Refused("--amend, but there is no commit to amend")
        if merge_heads(root):
            raise Refused("--amend, but a merge is in progress, and `git commit --amend` "
                          "refuses one; finish or abort the merge first")
        return git(["rev-parse", "HEAD^@"], root).split()
    head = _revision("HEAD", root)
    return ([head] if head else []) + merge_heads(root)


def check(message, root, amend=False, signing=False, verbatim=None):
    """(items, flags, trailer line) for the staged change and this message.

    The listing's diff is against the commit's parents (commit_parents): one
    parent, or none, is a plain diff; a merge lists only what it changed. The
    trailer does not depend on that diff. A Verbatim passed in is filled with
    the verbatim text skipped; the signing call adds the `; verbatim:` part to the trailer.
    The pre-commit hook runs after the message is accepted and before anything
    is listed or hashed.
    """
    refuse_non_utf8_commit_encoding(root)
    refuse_non_utf8_message(message)
    refuse_bare_cr(message)
    refuse_configured_trailers(root)
    refuse_comment_lines(message, root)
    if not message_body(message):
        raise Refused("the commit message is empty; write it first, then run the check on it")
    parents = commit_parents(root, amend)
    run_pre_commit(root, signing)
    refuse_delta_markers(root, parents)
    items, flags = prose_in(root, parents, lambda path: read_staged(path, root), verbatim)
    return items, flags, snapshot(message, root)


def cold_counts(fixed, kept):
    """What a commit's trailer value says of its cold read, after `; cold read: `."""
    total = fixed + kept
    if not total:
        return "no findings"
    return f"{total} finding{'' if total == 1 else 's'}, {fixed} fixed, {kept} kept"


def understood_counts(items, fixed, kept):
    """What a commit's trailer value says of the cold reader's understood
    lines, after `; understood: `: how many items; then, of the lines that
    did not match what the writer meant, how many were fixed and how many
    were kept."""
    return f"{items} item{'' if items == 1 else 's'}, {fixed} fixed, {kept} kept"


def counts_valid(counts, understood=None):
    """Whether counts and understood, a trailer value's cold-read and
    understood counts, are each None (the value has none) or in the one form
    cold_counts or understood_counts prints. Understood counts also need at
    least one item, and no more lines fixed and kept than items."""
    if understood is not None:
        found = re.fullmatch(r"([0-9]+) items?, ([0-9]+) fixed, ([0-9]+) kept", understood)
        if not found:
            return False
        items, fixed, kept = (int(group) for group in found.groups())
        if not items or fixed + kept > items or understood != understood_counts(items, fixed, kept):
            return False
    if counts is None or counts == "no findings":
        return True
    found = re.fullmatch(r"[0-9]+ findings?, ([0-9]+) fixed, ([0-9]+) kept", counts)
    return bool(found) and counts == cold_counts(int(found.group(1)), int(found.group(2)))


def verify_staged(line, message, root):
    """(ok, reason) for a trailer line `prose check` printed, against the
    staged tree and this message now. The commit script runs this just before
    it commits. A failing reason starts with `unrecognised`, `mismatch` or
    `tree`, as verify_commit's does."""
    found = re.fullmatch(r"%s: %s" % (KEY, TRAILER.pattern), line.strip())
    if not found:
        return False, f"unrecognised: {line.strip()}"
    tree_half, message_half = found.group("tree"), found.group("message")
    if not counts_valid(found.group("cold"), found.group("understood")) \
            or not verbatim_part_valid(found.group("verbatim")):
        return False, f"unrecognised: {line.strip()}"
    tree = git(["write-tree"], root).strip()
    if found.group("compacted") is not None:
        # Each file listed as compacted is one whose compaction this clone
        # verified and reviewed for the staged blob: the value was minted by
        # the signing call, not added by hand.
        listed = found.group("compacted").split(", ")
        compact = compactor()
        checked = compact.compacted_paths(
            git(["rev-parse", "--show-toplevel"], root).rstrip("\n"),
            False, pass_dir(root))
        if listed != sorted(set(listed)) or not set(listed) <= set(checked):
            return False, (
                f"tree: the {KEY}: trailer lists as compacted a file whose staged copy was not "
                f"verified and reviewed with `prose compact`; run both calls of `prose check` "
                f"again"
            )
    if message_half != message_hash(message):
        return False, (
            f"mismatch: the {KEY}: trailer does not match the commit message; the message "
            f"changed after `prose check`, or the trailer did not come from it"
        )
    if not tree.startswith(tree_half):
        return False, (
            f"tree: the {KEY}: trailer does not match the staged files; they changed "
            f"after `prose check`"
        )
    # The counts are recomputed as the signing call computed them, so a
    # hand-typed count is refused, not only a malformed one.
    verbatim = Verbatim()
    prose_in(root, commit_parents(root), lambda path: read_staged(path, root), verbatim,
             comments=False)
    reason = verbatim_mismatch(found.group("verbatim"), verbatim)
    if reason:
        return False, reason
    return True, "checked"


def last_trailer(sha, key, root):
    """The last non-blank value of the commit's `key` trailers; "" when every
    one is blank, None when it has none.

    Each line is split at its first `:`, the only separator git() lets git
    use."""
    lines = git(["log", "-1", f"--format=%(trailers:key={key},unfold)", sha], root)
    values = [line.split(":", 1)[1].strip() for line in lines.split("\n") if ":" in line]
    if not values:
        return None
    filled = [value for value in values if value]
    return filled[-1] if filled else ""


def verify_commit(sha, root):
    """(ok, reason). The reason starts with its kind: missing,
    unrecognised, mismatch (the message half) or tree (only the tree half)."""
    sha = git(["rev-parse", "--verify", f"{sha}^{{commit}}"], root).strip()
    parents = git(["log", "-1", "--format=%P", sha], root).split()
    if len(parents) > 1:
        return True, "merge commit, not checked"
    # `missing` means git sees no Prose key at all. A key with a blank value
    # (empty, spaces, a no-break space) is unrecognised.
    value = last_trailer(sha, KEY, root)
    if value is None:
        return False, f"missing: no {KEY}: trailer"
    # `prose check` refuses a non-UTF-8 i18n.commitEncoding, so a commit under
    # another label was made with config the check did not see (`git -c` at
    # commit). Reading it converts the message from that label, or, where git
    # cannot convert, shows the bytes that other readers decode differently.
    encoding = git(["log", "-1", "--format=%e", sha], root).strip()
    if encoding and encoding.lower() not in ("utf-8", "utf8"):
        return False, (f"mismatch: the message is stored as {encoding}, and `prose check` "
                       f"signs only UTF-8 messages")
    found = TRAILER.fullmatch(value)
    if not found or not counts_valid(found.group("cold"), found.group("understood")) \
            or not verbatim_part_valid(found.group("verbatim")):
        return False, f"unrecognised: {KEY}: {value}"
    if found.group("compacted") is not None:
        # A file listed as compacted must be one this commit changed.
        listed = found.group("compacted").split(", ")
        changed = set(filter(None, git(["diff-tree", "--root", "--no-commit-id", "-r", "-z",
                                        "--name-only", "--no-renames", sha], root).split("\0")))
        if listed != sorted(set(listed)) or not set(listed) <= changed:
            return False, (f"tree: the {KEY}: trailer lists as compacted a file this commit "
                           f"did not change: {found.group('compacted')}")
    tree_half, message_half = found.group("tree"), found.group("message")
    message = git(["log", "-1", "--format=%B", sha], root)
    if not committed_message_matches(message, message_half):
        return False, (
            f"mismatch: the {KEY}: trailer does not match the commit's message; the message "
            f"changed after `prose check` (a git hook such as prepare-commit-msg may have "
            f"edited it), or the trailer did not come from it"
        )
    tree = git(["rev-parse", f"{sha}^{{tree}}"], root).strip()
    if not tree.startswith(tree_half):
        return False, (
            f"tree: the {KEY}: trailer matches the message but not the commit's files; "
            f"the staged files changed after `prose check`"
        )
    # The counts are recomputed from the commit against its parent, with the
    # .gitattributes the commit holds, as the signing call read the index.
    verbatim = Verbatim()
    prose_in(root, parents, lambda path: git(
        ["-c", "core.precomposeUnicode=false", "show", f"{sha}:{path}"], root), verbatim,
        source=sha, comments=False)
    reason = verbatim_mismatch(found.group("verbatim"), verbatim)
    if reason:
        return False, reason
    return True, "checked"


# ---------------------------------------------------------------------------
# Posted text
# ---------------------------------------------------------------------------

def _post_lines(text):
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _footer(text):
    """(body, footer hash or None, whether the footer defers the cold read).
    The body is normalised for hashing: line endings to LF, trailing blanks
    off each line and off the end."""
    lines = _post_lines(text)
    found = FOOTER.match(lines[-1]) if lines else None
    deferred = DEFERRED_FOOTER.match(lines[-1]) if lines and not found else None
    if found or deferred:
        lines = lines[:-1]
        while lines and not lines[-1]:
            lines.pop()
    hit = found or deferred
    return "\n".join(lines), (hit.group(1) if hit else None), bool(deferred)


def split_footer(text: str) -> "tuple[str, Optional[str]]":
    """(body, footer hash or None), as _footer reads them."""
    body, found, _ = _footer(text)
    return body, found


def deferred_footer(text: str) -> bool:
    """Whether the text ends with a footer that defers its cold read."""
    return _footer(text)[2]


def footer_hash(body, deferred=False):
    salted = (DEFERRED_SALT if deferred else "") + body
    return hashlib.sha256(salted.encode("utf-8", TEXT_ERRORS)).hexdigest()[:FOOTER_LENGTH]


def sign(text, deferred=False):
    body, _ = split_footer(text)
    if not body.strip():
        raise Refused("nothing to sign: the text is empty")
    note = f" {DEFERRED_NOTE}" if deferred else ""
    return f"{body}\n\nprose ✓ {footer_hash(body, deferred)}{note}\n"


def verify_post(text):
    body, found, deferred = _footer(text)
    if found is None:
        return False, "no `prose ✓ <hash>` footer on the last line"
    if found != footer_hash(body, deferred):
        return False, "the footer does not match the text above it (edited after signing?)"
    return True, f"signed, {DEFERRED_NOTE[1:-1]}" if deferred else "signed"


# ---------------------------------------------------------------------------
# The posting hook
# ---------------------------------------------------------------------------

# Appended to each reason the shared reader gives for a post it cannot
# read: how to post text the hook can check.
SIGN_INTO_FILE = (
    " To post longer text, sign it into a file and pass that: prose.py sign --goals "
    "'...' prints the rules and a pass token; then prose.py sign --pass <token> < "
    "draft.md > signed.md, and gh ... --body-file signed.md.")
READER_MISSING = (
    f"the shared command reader is missing (expected at {GH_SHELL}), so what this call "
    "posts cannot be read. Fix the install first: reinstall shared-skills with "
    "python3 ~/.claude/skills/manage-skills/scripts/skills.py doctor")


# The word api with no letter, digit, `_`, `/` or `.` before it, and none of
# those or `-` after it, as the shared reader matches it.
API_TEXT = re.compile(r"(?<![\w/.])api(?![\w/.-])")
# What must come before an api word for _may_post: the text github_app, or a
# python word and then a `$` or backtick. Broader than the shared reader's
# coarse match, which needs github_app as a whole script or module word.
API_LEADS = (re.compile("github_app"),
             re.compile(r"(?<![\w.-])python(?:3(?:\.[0-9]+)?)?(?![\w.-]).*?[$`]", re.S))


def _may_post(payload, host):
    """Whether a call may post, judged without the shared reader; posts_in
    blocks each call it counts. It counts a shell command whose text holds
    gh as a word (GH_TEXT), discord_bot.py or linear_app.py, or the word api
    after the text github_app or after python and then a `$` or backtick,
    since a github-app api call holds no gh word; a GitHub MCP tool; or, on
    Cursor, any tool of an MCP server whose name holds "github"."""
    if host == "cursor" and "command" in payload and "tool_name" not in payload:
        command = payload.get("command")
    else:
        tool = payload.get("tool_name") or ""
        server = payload.get("mcp_server_name") or ""
        if GITHUB_MCP.match(tool) or (host == "cursor" and "github" in str(server).lower()):
            return True
        tool_input = payload.get("tool_input")
        command = tool_input.get("command") if tool == "Bash" and isinstance(tool_input, dict) \
            else None
    if not isinstance(command, str):
        return False
    # Each lead is searched for separately. One regex holding both leads
    # would match a python word first, through to a `$` past the api, and
    # never try a github_app before that api.
    leads = (lead.search(command) for lead in API_LEADS)
    return bool(GH_TEXT.search(command) or "discord_bot.py" in command or "linear_app.py" in command
                or any(found and API_TEXT.search(command, found.end()) for found in leads))


def posts_in(payload, host):
    """([(where, text)], why or None): the bodies this tool call would post,
    read by the shared post reader, and why the call cannot be read when it
    may post text the reader cannot see, with SIGN_INTO_FILE added. Titles
    are left out, since prose signs bodies only. When the shared reader
    cannot be imported, a call that may post (_may_post) gets READER_MISSING
    as its why."""
    if post_reader is not None:
        found = post_reader.read_posts(payload, host)
        if isinstance(found, post_reader.Unreadable):
            return [], found.why + SIGN_INTO_FILE
        if isinstance(found, post_reader.NoPost):
            return [], None
        return [(post.where, post.body) for post in found if not post.title], None
    return [], READER_MISSING if _may_post(payload, host) else None


# gh, for reading a pull request's body before a hand-back.
GH = shutil.which("gh") or "gh"
GH_TIMEOUT = 30
PR_BODY_VERBS = {"create", "new", "edit"}
PR_BODY_TOOLS = {"create_pull_request", "update_pull_request"}
HANDBACK_PASS = ("current-state pass due for: each doc the pull request changes, and its title. "
                 "It was handed back for review ({what}): flag and fix any that still describes "
                 "work as unfinished or to come.")
# Appended to HANDBACK_PASS when the body has been written and no review was
# requested from anyone but the author and bots.
BODY_KEPT = (" Leave the body as it is: it has been written, and nobody new was asked to "
             "review it. A reader who has read a body won't reread it, so an update is wasted.")
# Appended to HANDBACK_PASS in BODY_KEPT's place when the hook could not read
# the body.
BODY_UNREAD = (" This hook could not read the body. If it holds only link lines and blocks a "
               "tool writes between its own markers, write it now, whoever reviews it, the "
               "person you work for included; otherwise leave it as it is.")
# Appended to HANDBACK_PASS when the body has never been written
# (BODY_DUE_FIRST), whoever reviews it; when a review was requested from
# a person other than the author, bots aside (BODY_DUE_KNOWN); or when one
# may have been, because the author is unknown (BODY_DUE_UNKNOWN). BODY_DUE
# follows each.
BODY_DUE_FIRST = (" Pull request body due: it holds only link lines and blocks a tool writes "
                  "between its own markers, and the pull request now goes to its first "
                  "reviewer, whoever that is, the person you work for included.")
BODY_DUE_KNOWN = (" Pull request body due: a review was requested from {reviewers}, not the "
                  "author ({author}).")
BODY_DUE_UNKNOWN = (" Pull request body due if a review was requested from anyone but the "
                    "author among {reviewers}: this hook could not tell the pull request's "
                    "author.")
BODY_DUE = (" Have a fresh agent write the body from durable sources (specs, decision records, "
            "code and tasks.md), never from the current body, as an introduction for a "
            "first-time reader that says what the pull request builds on. Replace the current "
            "body rather than updating it, and sign it with its cold read. Keep its link lines "
            "(`Closes #N`, `Part of #N`) and any block a tool writes between its own markers.")
# Said after a call that creates a pull request, draft or not, whose body has
# no link line.
LINK_NOTE = ("The new pull request's body has no link line: add a line starting `Closes #N` for "
             "each issue it closes and one starting `Part of #N` for each it partly implements. "
             "A keyword mid-sentence makes no link line. If it has no issue, it needs no link "
             "line.")
# A link line, read as the sequencer skill's spec reads a pull request's
# tie to an issue: a line that starts with `Part of`, or with one of
# GitHub's closing keywords in any letter case, then one space and #N or
# owner/repo#N. A `Part of` mid-sentence, as in "Implements the docs part
# of #107", ties nothing, so it gets the reminder. Unlike the sequencer,
# this also reads lines inside code fences, so a fenced `Closes #4` line
# suppresses the reminder. Skipping fences needs a Markdown parser that
# finds the fences GitHub renders, and each hand-written one missed cases,
# such as a fence opened in a list item. A missed reminder costs one note.
LINK_LINE = re.compile(
    r"(?:(?i:close[sd]?|fix(?:es|ed)?|resolve[sd]?)|Part of) "
    r"(?:[A-Za-z0-9-]+/[A-Za-z0-9._-]+)?#\d+(?!\w)")


def has_link_line(body):
    """Whether a pull request body holds a link line (LINK_LINE)."""
    return any(LINK_LINE.match(line) for line in re.split(r"\r\n|\r|\n", body))


# A line that opens or closes a block a tool writes into a pull request's
# body, such as `<!-- sequencer:begin -->`; group 1 names the tool.
TOOL_MARKER = re.compile(r"\s*<!--\s*([\w.-]+):(begin|end)\s*-->\s*")


def unwritten_body(body):
    """Whether a pull request's body has never been written: leaving out
    its prose footer, each line is blank, a link line (LINK_LINE), or
    inside a block from a `<!-- name:begin -->` line to its
    `<!-- name:end -->` line. A begin with no matching end makes the lines after it count as written,
    so a malformed block never asks for a body that may be there. A link
    line counts whatever follows its #N, so `Fixes #12: <a sentence>`
    alone is unwritten. Counting only a bare #N would call `Closes #12
    (partly)` written, and the first reviewer would get no body."""
    lines = re.split(r"\r\n|\r|\n", split_footer(body)[0])
    i = 0
    while i < len(lines):
        line = lines[i]
        opening = TOOL_MARKER.fullmatch(line)
        if opening and opening.group(2) == "begin":
            end = next((j for j in range(i + 1, len(lines))
                        if (m := TOOL_MARKER.fullmatch(lines[j]))
                        and m.group(1) == opening.group(1) and m.group(2) == "end"), None)
            if end is None:
                return False
            i = end + 1
            continue
        if line.strip() and not LINK_LINE.match(line):
            return False
        i += 1
    return True


def created_bodies(payload, host):
    """The body of each pull request the call creates, draft or not: by
    `gh pr create` or `gh pr new` (not a dry run), or the GitHub MCP's
    create_pull_request, whose missing body counts as empty and so gets the
    reminder. A gh create's body is read as the posting hook reads it. A
    create with no body flag, such as `--fill`, or with a body the hook
    cannot read, is left out and gets no reminder, since its body is
    unknown here."""
    if handbacks is None:
        return []
    kind, tool, tool_input = handbacks.call_of(payload, host)
    if kind == "mcp":
        if tool != "create_pull_request":
            return []
        body = tool_input.get("body")
        return [body if isinstance(body, str) else ""]
    command = tool_input.get("command") if kind == "shell" else None
    if post_reader is None or not isinstance(command, str):
        return []
    bodies = [text for where, text in posts_in(payload, host)[0]
              if where.split()[1:3] in (["pr", "create"], ["pr", "new"])]
    args = post_reader.gh_command(command) if bodies else None
    if args:
        flags, _ = handbacks.gh_flags(READER, args[1], args[2:])
        if handbacks.switch(flags, "--dry-run"):
            return []
    return bodies


def handbacks_of(payload, host):
    """[Handback] the call makes, read by the shared handbacks.py."""
    return handbacks_and_sole(payload, host)[0]


def handbacks_and_sole(payload, host):
    """([Handback], sole): the hand-backs the call makes; and sole, that
    hand-back when it is the only one and nothing else in the command, such
    as a variable assignment like GH_TOKEN=, can change what gh does, else
    None. handbacks.py's handbacks_in has the full rule."""
    if handbacks is None or not isinstance(payload, dict):
        return [], None
    try:
        found, sole, _ = handbacks.handbacks_in(READER, payload, host)
    except Exception:  # noqa: BLE001 - a reader bug must not block a post
        return [], None
    return found, sole


def pr_body_post(where, payload, host):
    """Whether a post is a pull request's body. The where argument names the
    post in posts_in's form, such as `gh pr edit`. A body is posted by gh pr
    create, new or edit, or as the body of the GitHub MCP's
    create_pull_request or update_pull_request."""
    if where.startswith("gh pr "):
        return where.split()[2] in PR_BODY_VERBS
    tool = payload.get("tool_name") if isinstance(payload.get("tool_name"), str) else ""
    return where == "body" and GITHUB_MCP.sub("", tool) in PR_BODY_TOOLS


def pr_body(handback, payload, host):
    """The body of the pull request a hand-back names, from GitHub. None for
    a create, whose pull request does not exist yet; when findable says the
    pull request cannot be looked up; or when gh fails."""
    if handback.kind == "create":
        return None  # the pull request does not exist yet
    if not findable(handback, payload, host):
        return None
    return pr_field(handback, payload, "body", ".body")


def findable(handback, payload, host):
    """Whether the pull request a hand-back names can be looked up.

    A number or branch names a pull request only in the repository of the
    directory gh ran in, which the hook cannot always know. It can when the
    hand-back names a URL, or a repository with `-R` or GH_REPO
    (handback.named()). It can also when the shell command is one gh call
    and nothing else, since gh then ran in the directory the payload names
    (handbacks.where). github-app's script, which runs gh as a GitHub App,
    leaves that directory as it is, so handbacks.gh_alone counts a gh call
    through it too. Cursor gives the command at the payload's top level,
    other hosts under tool_input."""
    if handback.named():
        return True
    command = (payload.get("command") if host == "cursor" and "command" in payload
               else (payload.get("tool_input") or {}).get("command")
               if isinstance(payload.get("tool_input"), dict) else None)
    return handbacks.gh_alone(READER, command)


def pr_field(handback, payload, field, jq):
    """One field of the pull request a hand-back names, from `gh pr view`
    with --json field --jq jq; None when gh cannot show it."""
    args = ["pr", "view", *([handback.selector] if handback.selector else []),
            "--json", field, "--jq", jq]
    if handback.repo:
        args += ["-R", handback.repo]
    return run_gh(args, payload)


def run_gh(args, payload):
    """gh's output for args, run in the payload's directory
    (handbacks.where); None when it fails."""
    try:
        out = subprocess.run([GH, *args], cwd=handbacks.where(payload), capture_output=True,
                             text=True, timeout=GH_TIMEOUT, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def pr_view(handback, payload, host):
    """(author's login, body) of the existing pull request a hand-back
    names, from one `gh pr view --json author,body`; either is None when
    gh does not give it. None when findable says the pull request cannot
    be looked up, or when gh fails."""
    if not findable(handback, payload, host):
        return None
    args = ["pr", "view", *([handback.selector] if handback.selector else []),
            "--json", "author,body"]
    if handback.repo:
        args += ["-R", handback.repo]
    try:
        data = json.loads(run_gh(args, payload) or "")
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    author, body = data.get("author"), data.get("body")
    login = author.get("login") if isinstance(author, dict) else None
    login = login.strip() if isinstance(login, str) else ""
    return login or None, body if isinstance(body, str) else None


def creator(handback, sole, payload):
    """The login of the author of the pull request a create makes, or None
    when it cannot be told without guessing. It is the account gh is
    signed in as. The hook's own `gh api user` sees that same account only
    when the create is the command's sole hand-back and nothing else in
    the command, such as a `cd` or a GH_TOKEN= assignment, can change where
    or as whom gh runs (handbacks_in's sole). The GitHub MCP server signs in on its own, so its create's author is
    unknown."""
    if handback is not sole or not handback.what.startswith("gh "):
        return None
    login = (run_gh(["api", "user", "--jq", ".login"], payload) or "").strip()
    return login or None


def is_bot(login):
    """Whether a reviewer is a bot, by name alone: gh's `@copilot`, or an
    app's login, which ends in `[bot]`. A bot reviews the diff whatever the
    body says, so it is no reader to write a body for."""
    login = login.casefold()
    return login == "@copilot" or login.endswith("[bot]")


def body_note(found, sole, payload, host):
    """What the hand-back note says of the pull request's body.

    It is due, whoever reviews, when the body has never been written
    (unwritten_body). Otherwise it is due when a review is requested from
    a person other than the author, and may be due when the author is
    unknown. Otherwise it is left as it is, with BODY_UNREAD in place of
    BODY_KEPT when a body could not be read.

    When the call makes one create, that create's body is the one the call
    gave, as created_bodies reads it, and reading it runs no gh. With
    several creates in one call, their bodies count as unread. Any other hand-back's
    body and author come from one gh call (pr_view). A create's author is
    looked up (creator) only when its body has been written and it
    requests a review from a person, never from bots alone."""
    creates = [h for h in found if h.kind == "create"]
    given = created_bodies(payload, host) if creates else []
    joining, unknown, unread = [], [], False
    for handback in found:
        if handback.kind == "create":
            view = None
            body = given[0] if len(creates) == 1 and len(given) == 1 else None
        else:
            view = pr_view(handback, payload, host)
            body = view[1] if view else None
        if body is None:
            unread = True
        elif unwritten_body(body):
            return BODY_DUE_FIRST + BODY_DUE
        people = [r for r in handback.reviewers if not is_bot(r)]
        if not people:
            continue
        author = creator(handback, sole, payload) if handback.kind == "create" \
            else view[0] if view else None
        if author is None:
            unknown += people
        else:
            joining += [(r, author) for r in people if r.casefold() != author.casefold()]
    if joining:
        return BODY_DUE_KNOWN.format(
            reviewers=", ".join(r for r, _ in joining),
            author=", ".join(sorted({a for _, a in joining}))) + BODY_DUE
    if unknown:
        return BODY_DUE_UNKNOWN.format(reviewers=", ".join(unknown)) + BODY_DUE
    return BODY_UNREAD if unread else BODY_KEPT


def hook_post(raw, host):
    """(exit code, stdout, stderr) for one posting-hook call."""
    allow = (0, '{"permission":"allow"}\n' if host == "cursor" else "", "")
    try:
        payload = json.loads(raw)
    except ValueError:
        return allow
    if not isinstance(payload, dict):
        return allow
    posts, why = posts_in(payload, host)
    problems = [why] if why else []
    found = handbacks_of(payload, host)
    for where, text in posts:
        ok, reason = verify_post(text)
        if not ok:
            problems.append(f"{where}: {reason}")
        elif deferred_footer(text) and (found or not pr_body_post(where, payload, host)):
            problems.append(
                f"{where}: signed with its cold read deferred to the hand-back, and this post "
                + ("hands the pull request back for review" if found
                   else "is not a pull request body")
                + ", so it needs its cold read: sign it without --defer-cold-read")
    if not problems and not any(pr_body_post(w, payload, host) for w, _ in posts):
        for handback in found:
            body = pr_body(handback, payload, host)
            if body is not None and deferred_footer(body):
                return _block_handback(handback, host)
    if not problems:
        return allow
    message = (
        "prose: blocked, because this post does not end with a valid prose footer.\n"
        + "".join(f"  - {p}\n" for p in problems)
        + "Run the first call, which prints the rules and a pass token; do the prose pass "
        "over the text; then sign exactly the final text and post what it prints, unedited:\n"
        f"  {_prose_command()} sign --goals '<reader goals>'\n"
        f"  {_prose_command()} sign --pass <token> < body.md > signed.md\n"
    )
    if host == "cursor":
        flat = message.replace("\n", " ").strip()
        return 0, json.dumps({"permission": "deny", "user_message": flat, "agent_message": flat}) + "\n", ""
    return 2, "", message


def _block_handback(handback, host):
    """The block for a hand-back whose pull request's body still defers its
    cold read."""
    target = handback.selector or "<pull request>"
    message = (
        f"prose: blocked this hand-back for review ({handback.what}), because the pull "
        "request's body was signed with its cold read deferred to the hand-back. Do the "
        "body's cold read now: run the first call, do the pass, sign the body without "
        "--defer-cold-read (the signing call prints the cold-read brief), post it, and "
        "hand back again:\n"
        f"  {_prose_command()} sign --goals '<reader goals>'\n"
        f"  {_prose_command()} sign --pass <token> < body.md > signed.md\n"
        f"  gh pr edit {target} --body-file signed.md\n")
    if host == "cursor":
        flat = message.replace("\n", " ").strip()
        return 0, json.dumps({"permission": "deny", "user_message": flat,
                              "agent_message": flat}) + "\n", ""
    return 2, "", message


# Claude Code runs a PostToolUse hook only after a call that succeeded; a
# failed call gets PostToolUseFailure. A failed hand-back most likely did not
# happen, so no pass is asked for: a missed one costs only the pass the next
# hand-back asks for. spec-check's hook does run on a failure, since a
# hand-back that did go through must still be taken back.
FAILED_EVENTS = {"PostToolUseFailure"}


def hook_handback(raw, host):
    """(exit code, stdout, stderr) for the hook after a tool call, as
    context for the agent: the current-state pass a hand-back starts, and
    whether the pull request's body is due; and, after a create whose body
    has no link line, LINK_NOTE."""
    try:
        payload = json.loads(raw)
    except ValueError:
        return 0, "", ""
    if not isinstance(payload, dict) or payload.get("hook_event_name") in FAILED_EVENTS:
        return 0, "", ""
    found, sole = handbacks_and_sole(payload, host)
    notes = []
    if found:
        notes.append(HANDBACK_PASS.format(what=", ".join(h.what for h in found))
                     + body_note(found, sole, payload, host))
    if not all(has_link_line(body) for body in created_bodies(payload, host)):
        notes.append(LINK_NOTE)
    if not notes:
        return 0, "", ""
    note = "prose: " + " ".join(notes)
    if host == "cursor":
        return 0, json.dumps({"additional_context": note}) + "\n", ""
    name = payload.get("hook_event_name")
    return 0, json.dumps({"hookSpecificOutput": {
        "hookEventName": name if isinstance(name, str) and name else "PostToolUse",
        "additionalContext": note}}) + "\n", ""


# ---------------------------------------------------------------------------
# The pass token
# ---------------------------------------------------------------------------

# The exit status of a first call: it printed the rules and a pass token, and
# signed nothing. Errors exit 2.
PASS_ISSUED = 4
# A token signs once, within this many seconds of being issued.
PASS_LIFETIME = 2 * 60 * 60
# A session's first-call mark is deleted this long after it was last written.
SESSION_LIFETIME = 30 * 24 * 60 * 60
PASS_TOKEN = re.compile(r"[0-9a-f]{16}")
# Claude Code sets this for the commands its Bash tool runs; it equals the
# session_id in a hook's payload.
SESSION_ENV = "CLAUDE_CODE_SESSION_ID"


def user_state_dir():
    """prose's directory in the user's state home. It holds the session
    marks, and the tokens of a call run outside any repository."""
    base = os.environ.get("XDG_STATE_HOME", "")
    if not os.path.isabs(base):
        base = os.path.join(os.path.expanduser("~"), ".local", "state")
    return pathlib.Path(base) / "prose"


def pass_dir(root=None):
    """Where the pass tokens live: prose/passes in the repository's git
    directory, which is never committed and goes with the clone; outside a
    repository, in the user's state home."""
    try:
        found = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=root or ".",
                               capture_output=True, text=True, check=False)
    except OSError:
        found = None
    if found is not None and found.returncode == 0 and found.stdout.strip():
        return pathlib.Path(root or ".").resolve() / found.stdout.strip() / "prose" / "passes"
    return user_state_dir() / "passes"


def _private_dir(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def _prune(directory, lifetime, now):
    """Delete the files in directory last written more than lifetime ago."""
    try:
        entries = list(directory.iterdir())
    except OSError:
        return
    for entry in entries:
        try:
            if now - entry.stat().st_mtime > lifetime:
                entry.unlink()
        except OSError:
            pass


def session_mark(session):
    """The file whose presence says a first call ran in this session."""
    name = session if re.fullmatch(r"[A-Za-z0-9_-]{1,128}", session) \
        else hashlib.sha256(session.encode("utf-8", TEXT_ERRORS)).hexdigest()
    return user_state_dir() / "sessions" / name


def mark_session(session, now=None):
    """Record that a first call ran in this session, which opens the gate."""
    if not session:
        return
    now = time.time() if now is None else now
    sessions = _private_dir(user_state_dir() / "sessions")
    _prune(sessions, SESSION_LIFETIME, now)
    session_mark(session).touch()


# What each kind of token signs, for the refusal when it is used for the other.
KINDS = {"check": "a commit", "sign": "a post"}


def issue_pass(goals, kind, session, root=None, rules=()):
    """A new token for these goals and this command ("check" or "sign"),
    recorded so one signing call of that command can spend it. rules are
    check's per-file GoalRules. With a session id, also marks the session."""
    now = time.time()
    passes = _private_dir(pass_dir(root))
    _prune(passes, PASS_LIFETIME, now)
    token = secrets.token_hex(8)
    # Written whole under another name, then renamed: a concurrent redeem
    # never reads half a token. Its name has no token's shape, so a redeem
    # never matches it.
    draft = passes / f".{token}.{os.getpid()}"
    with open(draft, "x", encoding="utf-8") as handle:
        json.dump({"goals": goals, "kind": kind, "issued": now,
                   "files": _rule_record(rules)}, handle)
    os.replace(draft, passes / token)
    mark_session(session, now)
    return token


AGAIN = "Run the command again with --goals in place of --pass; that prints the rules and a new token."


def _rule_record(rules):
    """GoalRules as a token records them: [pattern, [goal, ...]] each,
    sorted, since which rule a file gets does not depend on their order."""
    return sorted([rule.pattern, list(rule.goals)] for rule in rules)


def redeem_pass(token, goals, kind, root=None, rules=()):
    """(goals, GoalRules) this token was issued for. Refused when the token is
    unknown, spent, expired, or was issued for other goals or rules or the
    other command. It stays unspent."""
    path = pass_dir(root) / token if PASS_TOKEN.fullmatch(token) else None
    try:
        record = json.loads(path.read_text(encoding="utf-8")) if path else None
    except FileNotFoundError:
        record = None
    except (OSError, ValueError) as error:
        raise Refused(f"could not read pass token {token}: {error}")
    # A token issued before per-file goals has no "files"; it records none.
    files = record.get("files", []) if isinstance(record, dict) else None
    if not isinstance(record, dict) or not isinstance(record.get("goals"), list) \
            or not isinstance(record.get("issued"), (int, float)) \
            or not isinstance(files, list) \
            or not all(isinstance(entry, list) and len(entry) == 2 and isinstance(entry[0], str)
                       and isinstance(entry[1], list) for entry in files):
        raise Refused(f"pass token {token} is unknown or already used; each token signs once. {AGAIN}")
    if record.get("kind") != kind:
        raise Refused(f"pass token {token} was issued for {KINDS.get(record.get('kind'), 'another text')}, "
                      f"not {KINDS[kind]}. Each text gets its own first call, with the goals of its "
                      f"own reader. {AGAIN}")
    if time.time() - record["issued"] > PASS_LIFETIME:
        path.unlink(missing_ok=True)
        raise Refused(f"pass token {token} has expired; a token lasts "
                      f"{PASS_LIFETIME // 3600} hours. {AGAIN}")
    if goals and goals != record["goals"]:
        raise Refused(f"these goals differ from the ones pass token {token} was issued for: "
                      + "; ".join(record["goals"])
                      + ". Pass the same goals, or none. To change them, run the command "
                      "again with the new --goals in place of --pass.")
    if rules and _rule_record(rules) != sorted(files):
        raise Refused(f"these per-file reader goals differ from the ones pass token {token} was "
                      "issued for. Pass the same --goals-for and --goals-file, or none. To change "
                      "them, run the command again with them in place of --pass.")
    return record["goals"], [GoalRule(pattern, tuple(goals), "the first call")
                             for pattern, goals in files]


def spend_pass(token, root=None):
    """Delete the token, so it cannot sign again. Refused when another call
    spent it first."""
    try:
        (pass_dir(root) / token).unlink()
    except FileNotFoundError:
        raise Refused(f"pass token {token} is unknown or already used; each token signs once. {AGAIN}")


def print_pass(token, next_commands, stream=None):
    print(f"\nPass token: {token}. It signs once, within {PASS_LIFETIME // 3600} hours.\n",
          file=stream)
    print("Do the pass on the draft by the rules above. Then sign the final text; when it holds",
          file=stream)
    print("a changed comment, doc passage or post, this first prints a cold-read brief (step 5 of",
          file=stream)
    print("the pass):\n", file=stream)
    for command in next_commands:
        print(f"  {command}", file=stream)
    print(file=stream)


def _prose_command():
    return f"python3 {shlex.quote(str(INVOKED))}"


def next_check(token, message_file, amend, repo, report="", dispositions=""):
    words = ["check", "-F", message_file] + (["--amend"] if amend else []) \
        + (["--repo", repo] if repo != "." else []) + ["--pass", token] \
        + (["--cold-read", report] if report else []) \
        + (["--dispositions", dispositions] if dispositions else [])
    command = f"{_prose_command()} {' '.join(shlex.quote(w) for w in words)}"
    return command + ("   (the final message on stdin)" if message_file == "-" else "")


def next_sign(token, report="", dispositions=""):
    cold = (f" --cold-read {shlex.quote(report)}" if report else "") \
        + (f" --dispositions {shlex.quote(dispositions)}" if dispositions else "")
    return (f"{_prose_command()} sign --pass {token}{cold} < body.md > signed.md   "
            "(body.md: the final text)")


# ---------------------------------------------------------------------------
# The cold read
# ---------------------------------------------------------------------------

# The brief a cold reader gets. cold-read.md is the only copy of its text.
COLD_READ = HERE.parent / "cold-read.md"
# The exit status of a signing call that printed a cold-read brief and signed
# nothing. The token stays unspent.
COLD_READ_NEEDED = 5
# Where the printed command tells the agent to save the cold reader's report,
# and its answer to each finding.
REPORT_FILE = "cold-read.txt"
DISPOSITIONS_FILE = "dispositions.txt"


class ColdItem(NamedTuple):
    """One text in a cold-read brief: where the reader finds it, its reader's
    goals, the file it is in ("" for a post), the text itself when it is in
    no file, its (first, last) line pairs in the file (none for a post), and
    the runs of carried text in the whole file or post, as (start, end)
    offsets."""
    where: str
    goals: "tuple[str, ...]"
    path: str = ""
    text: str = ""
    spans: "tuple[tuple[int, int], ...]" = ()
    carried: "tuple[tuple[int, int], ...]" = ()


def _nonblank(text):
    return [line for line in text.replace("\r", "\n").split("\n") if line.strip()]


def _lines(span):
    first, last = span
    return f"line {first}" if first == last else f"lines {first}-{last}"


def cold_items(assigned):
    """Each changed comment block and doc passage the listing holds, as the
    cold reader takes them. The commit message is not read cold (Adam,
    2026-10-13), and a doc git diffs as binary has no passage to name."""
    found = []
    for item, rule in assigned:
        if item.path is None or item.deleted or not item.spans:
            continue
        _, _, goals = _goals_source(item, rule)
        if item.note == STRING_NOTE:
            for span in item.spans:
                found.append(ColdItem(f"A string in a YAML file, which its reader is shown as "
                                      f"text: {item.path}, {_lines(span)}, read under the keys "
                                      "above it.", tuple(goals), item.path, spans=(span,)))
        elif kind_of(item.path) == "comment":
            for span in item.spans:
                found.append(ColdItem(f"A code comment: {item.path}, {_lines(span)}, and the "
                                      "code it sits on.", tuple(goals), item.path, spans=(span,)))
        else:
            for span in item.spans:
                found.append(ColdItem(f"A doc passage: {item.path}, {_lines(span)}, read in "
                                      "its section.", tuple(goals), item.path, spans=(span,)))
    return found


def leave_out_carried(items: "list[ColdItem]", root: str, parents: "list[str]",
                      bases: "dict[str, str]") -> "list[ColdItem]":
    """The cold items that hold text to judge, each with the carried runs of
    its file. An item in a file with a source (carried.py's Sources) is left
    out when its lines hold only carried text. bases, {delta path: base spec},
    gives what an earlier call compared each delta with; this call adds what
    it compares the others with."""
    if not items:
        return []
    carried = carrier()

    def show(treeish: str, path: str) -> Optional[str]:
        try:
            return read_staged(path, root) if not treeish else git(
                ["-c", "core.precomposeUnicode=false", "show", f"{treeish}:{path}"], root)
        except Refused:
            return None

    def names(treeish: str) -> "list[str]":
        args = ["ls-tree", "-r", "--name-only", treeish] if treeish else ["ls-files"]
        return list(filter(None, git(args + ["-z", "--", "openspec/"], root).split("\0")))

    sources = carried.Sources(root, parents, default_branch(root), show, names, bases,
                              lambda why: print(f"prose: {why}", file=sys.stderr))
    runs: "dict[str, Optional[list[tuple[int, int]]]]" = {}
    texts: "dict[str, str]" = {}
    to_judge: "dict[str, list[tuple[int, int]]]" = {}
    found: "list[ColdItem]" = []
    for item in items:
        if item.path not in runs:
            texts[item.path] = staged_text(item.path, root)
            runs[item.path] = sources.runs(item.path, texts[item.path])
            to_judge[item.path] = carried.written(texts[item.path], runs[item.path] or [])
        held = runs[item.path]
        if held is None:
            found.append(item)
            continue
        if any(carried.within(texts[item.path], first, last, to_judge[item.path])
               for first, last in item.spans):
            found.append(item._replace(carried=tuple(held)))
    return found


def default_branch(root: str) -> str:
    """The first of origin/HEAD, origin/main, origin/master, main and master
    that the clone has, or ""."""
    for name in ("refs/remotes/origin/HEAD", "refs/remotes/origin/main",
                 "refs/remotes/origin/master", "refs/heads/main", "refs/heads/master"):
        if _revision(name, root) is not None:
            return name
    return ""


def cold_post(text: str, goals: "list[str]", token: str = "",
              source: str = "") -> "list[ColdItem]":
    """The post as cold-read items: one, or none when source, the body it
    replaces, holds each of its sentences. With carried text, the item shows
    only the sections that hold text to judge, the carried runs between
    token's marks."""
    body, _ = split_footer(text)
    carried = carrier()
    runs = carried.body_runs(body, source)
    if not runs:
        return [ColdItem("The post below.", tuple(goals), "", body)]
    sections = carried.changed_sections(body, runs)
    if not sections:
        return []
    shown = ["\n".join(carried.marked_lines(body, runs, token, first, last)).strip("\n")
             for first, last in sections]
    return [ColdItem("The post below: the sections that an edit of it changed.", tuple(goals),
                     "", "\n\n(sections that did not change are left out here)\n\n".join(shown),
                     carried=tuple(runs))]


EDITED_URL = re.compile(r"https://([\w.-]+)/([\w.-]+/[\w.-]+)/(?:issues|pull)/([0-9]+)/?")


def edited_body(url: str) -> str:
    """The source an edited body is compared with: the body GitHub holds for
    the issue or pull request at url, without its footer; "" when its cold
    read is deferred, since none has covered it. Refused when it cannot be
    read."""
    instead = ("Nothing is signed, and the token is kept. Signing without --edits has the whole "
               "body judged")
    found = EDITED_URL.fullmatch(url)
    if not found:
        raise Refused(f"--edits takes the URL of an issue or a pull request, such as "
                      f"https://github.com/<owner>/<repo>/issues/<number>, not {url}. {instead}")
    host, repo, number = found.groups()
    try:
        # An issue's endpoint serves a pull request's body too.
        out = subprocess.run([GH, "api", "--hostname", host, f"repos/{repo}/issues/{number}"],
                             capture_output=True, timeout=GH_TIMEOUT, check=False)
        why = out.stderr.decode("utf-8", errors="replace").strip() or f"gh exited {out.returncode}"
        body = json.loads(out.stdout)["body"] if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError) as error:
        raise Refused(f"cannot read the body of {url}: {error}. {instead}")
    except (ValueError, KeyError, TypeError):
        raise Refused(f"cannot read the body of {url}: gh's answer holds none. {instead}")
    if out.returncode != 0:
        raise Refused(f"cannot read the body of {url}: {why}. {instead}")
    # GitHub gives null for an empty body.
    return "" if not body or deferred_footer(body) else split_footer(body)[0]


def cold_read_header(token: str) -> str:
    """The line a cold reader's report starts with, binding it to one pass."""
    return f"cold-read {token}"


def dispositions_header(token):
    """The line a dispositions file starts with, binding it to the same pass."""
    return f"dispositions {token}"


# How much of a file the saved cold-read brief copies for each item, so the
# cold reader needs nothing but the brief. Lines shown before a comment, and
# after the code it sits on:
BRIEF_CONTEXT_LINES = 5
# The lines after a comment that stand for the code it sits on:
BRIEF_CODE_LINES = 40
# The most lines of a doc passage's section copied either side of the
# changed lines; the section's heading is always copied:
BRIEF_SECTION_REACH = 150
# The fewest lines either side of a doc passage copied whatever its headings
# say, so a line misread as a heading hides only lines beyond this reach:
BRIEF_SECTION_FLOOR = 40
# The line that ends the printed brief when the saved one goes on with the
# lines each item needs.
BRIEF_FILES_NOTE = ("The brief file goes on from here with the staged lines each item above "
                    "needs.")
# Headings by format: Markdown's `#`, and AsciiDoc's `= ` (the space keeps
# a Markdown setext underline from counting). Other formats get none:
# reStructuredText marks a heading by the line under it, and YAML's `#`
# starts a comment. With none, the section is the file, within the reach.
# _FENCE opens a code fence, inside which a `#` line is not a heading;
# _FENCE_CLOSE closes it: the fence characters and nothing after them.
_HASH_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]|$)")
_EQUALS_HEADING = re.compile(r"^(={1,6})[ \t]")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_FENCE_CLOSE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")
# An AsciiDoc delimited block, whose lines are not headings: a line of four
# or more of one of - . / = * + _ opens it, and the same line closes it.
_ADOC_BLOCK = re.compile(r"^(-{4,}|\.{4,}|/{4,}|={4,}|\*{4,}|\+{4,}|_{4,})[ \t]*$")
# Markdown files: these suffixes, and a doc with none, such as README.
_MARKDOWN_SUFFIXES = {".md", ".markdown", ".mdx", ""}


def _heading_pattern(path):
    suffix = pathlib.PurePosixPath(path.rstrip()).suffix.lower()
    if suffix in (".adoc", ".asciidoc"):
        return _EQUALS_HEADING
    return _HASH_HEADING if suffix in _MARKDOWN_SUFFIXES else None


def _headings(lines, pattern):
    """Each heading's (line number, level). Lines in a code fence are skipped,
    and so are those in an AsciiDoc delimited block or, in Markdown, in
    front matter at the top of the file or in an HTML comment."""
    found, fence, block, comment = [], None, None, False
    if pattern is None:
        return found
    markdown = pattern is _HASH_HEADING
    for number, line in enumerate(lines, start=1):
        if fence:
            closing = _FENCE_CLOSE.match(line)
            if closing and closing.group(1)[0] == fence[0] and len(closing.group(1)) >= len(fence):
                fence = None
            continue
        if block:
            if line.rstrip() == block:
                block = None
            continue
        if comment:
            comment = "-->" not in line
            continue
        if markdown and number == 1 and line.rstrip() == "---":
            block = "---"
            continue
        if markdown and line.lstrip().startswith("<!--"):
            comment = "-->" not in line
            continue
        delimiter = None if markdown else _ADOC_BLOCK.match(line)
        if delimiter:
            block = delimiter.group(1)
            continue
        opened = _FENCE.match(line)
        if opened:
            fence = opened.group(1)
            continue
        heading = pattern.match(line)
        if heading:
            found.append((number, len(heading.group(1))))
    return found


def _section(lines, span, path):
    """A doc passage's section: from the heading at or above its first line
    to the line before the next heading of the same or a higher level, cut
    to BRIEF_SECTION_REACH lines either side of the passage; the heading is
    always kept. With no heading above, the section starts at line 1. It
    never stops closer than BRIEF_SECTION_FLOOR lines to the passage."""
    first, last = span
    headings = _headings(lines, _heading_pattern(path))
    above = [(number, level) for number, level in headings if number <= first]
    start, level = above[-1] if above else (1, 0)
    end = len(lines)
    for number, other in headings:
        if number > last and (not above or other <= level):
            end = number - 1
            break
    ranges = [(start, start)] if above else []
    start = min(max(start, first - BRIEF_SECTION_REACH), first - BRIEF_SECTION_FLOOR)
    end = max(min(end, last + BRIEF_SECTION_REACH), last + BRIEF_SECTION_FLOOR)
    ranges.append((max(1, start), min(len(lines), end)))
    return ranges


def _sits_on(lines, span, path=""):
    """The line ranges a comment's brief shows: the comment, the
    BRIEF_CODE_LINES after it for the code it sits on, and
    BRIEF_CONTEXT_LINES either side. The reach is fixed, with no syntax
    rules, because a rule for where a block of code ends misreads some
    language's code. A docstring is a comment here too. In a YAML file, a comment or prose string also gets
    each key line it is nested under, so the reader sees what it belongs to."""
    first, last = span
    ranges = [(max(1, first - BRIEF_CONTEXT_LINES),
               min(len(lines), last + BRIEF_CODE_LINES + BRIEF_CONTEXT_LINES))]
    if pathlib.PurePosixPath(path.rstrip()).suffix.lower() in scanner().YAML_SUFFIXES:
        ranges += [(number, number) for number in _yaml_parents(lines, first)]
    return ranges


def _yaml_parents(lines, first):
    """The line numbers of the YAML lines above line number `first` that
    each enclose the one below: the nearest line indented less than it, then
    the nearest indented less than that, up to the margin. Blank and comment
    lines are passed over."""
    found, indent = [], None
    for number in range(min(first, len(lines)), 0, -1):
        line = lines[number - 1]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        width = len(line) - len(line.lstrip(" "))
        if indent is None:
            indent = width
        elif width < indent:
            found.append(number)
            indent = width
        if indent == 0:
            break
    return found


def _merged(ranges):
    merged = []
    for first, last in sorted(ranges):
        if merged and first <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], last))
        else:
            merged.append((first, last))
    return merged


def _brief_lines(text: str) -> "list[str]":
    """text's lines as a brief shows them. Split at "\n" only, as git
    numbers lines, so a bare CR does not shift the numbers the items give."""
    shown = text.encode("utf-8", TEXT_ERRORS).decode("utf-8", errors="replace")
    return [line.replace("\r", "") for line in shown.split("\n")]


def brief_files(items, texts, blocks=None, token=""):
    """The part of a saved cold-read brief after the items: for each file an
    item names, once, in the order first named, the staged lines its items
    need, with their numbers, so the reader needs nothing but the brief. A
    doc passage gets its section, a comment the code it sits on; a
    "(lines x-y left out)" line stands for each gap between them. Bytes that are not UTF-8 show as U+FFFD.
    blocks maps a path to its verbatim blocks' (first, last) lines. A block
    that the lines shown for an item reach is replaced, all of it, by one
    placeholder line numbered with the lines it stands for, so the reader
    knows text is there and every other line keeps its number.
    Each run of an item's carried text is put between token's marks."""
    blocks = blocks or {}
    paths = list(dict.fromkeys(item.path for item in items if item.path))
    if not paths:
        return ""
    out = ["", "From each named file, as staged, the lines its items need, each after "
               "its number:"]
    for path in paths:
        text = texts.get(path, "")
        lines = _brief_lines(text)
        if lines and lines[-1] == "":
            lines.pop()
        runs = next(item.carried for item in items if item.path == path)
        window = _sits_on if kind_of(path) == "comment" else _section
        ranges = []
        for item in items:
            if item.path == path and lines:
                for first, last in item.spans:
                    span = (max(1, min(first, len(lines))), max(1, min(last, len(lines))))
                    ranges += window(lines, span, path)
        # A window that reaches into a block takes the whole block, so its
        # placeholder always stands for all of it.
        # A block's end is not clamped to len(lines): masking blanks a final
        # end marker with no newline to an empty line, which the pop above
        # removed as a trailing newline.
        held = [(first, last) for first, last in blocks.get(path, ()) if first <= len(lines)]
        ranges = [(min([first] + [b for b, e in held if b <= last and e >= first]),
                   max([last] + [e for b, e in held if b <= last and e >= first]))
                  for first, last in ranges]
        starts = dict(held)
        width = len(str(len(lines)))
        out += ["", f"--- {path} ---"]
        shown = 0
        for first, last in _merged(ranges):
            if first > shown + 1:
                out.append(f"(lines {shown + 1}-{first - 1} left out)")
            number = first
            marked = lines[first - 1:last] if not runs else _brief_lines(
                "\n".join(carrier().marked_lines(text, runs, token, first, last)))
            while number <= last:
                if number in starts:
                    end = starts[number]
                    count = end - number + 1
                    out.append(f"{f'{number}-{end}':>{width}}  [verbatim block: {count} "
                               f"line{'' if count == 1 else 's'} not shown]")
                    number = end + 1
                    continue
                out.append(f"{number:>{width}}  {marked[number - first]}".rstrip())
                number += 1
            shown = last
        if shown < len(lines):
            out.append(f"(lines {shown + 1}-{len(lines)} left out)")
        out.append(f"--- end {path} ---")
    return "\n".join(out)


def cold_read_brief(token, items, root=None):
    """cold-read.md, then the line the report starts with, then the items.
    root is the repository that the items' paths are relative to."""
    try:
        brief = COLD_READ.read_bytes().decode("utf-8").strip("\n")
    except (OSError, UnicodeDecodeError) as error:
        raise Refused(f"cannot read the cold-read brief {COLD_READ}: {error}")
    lines = [brief, "", f"  {cold_read_header(token)}", ""]
    if root is not None:
        lines += [f"The files named below are in {pathlib.Path(root).resolve()}.", ""]
    lines += ["Items:"]
    for number, item in enumerate(items, start=1):
        lines += ["", f"{number}. {item.where}", "   Its reader's goals, most probable first:"]
        lines += [f"   - {goal}" for goal in item.goals]
        if item.text:
            lines += ["", "   ----"]
            lines += [f"   {line}".rstrip() for line in item.text.strip("\n").split("\n")]
            lines += ["   ----"]
    return "\n".join(lines)


def print_cold_read(token, items, next_command, stream=None, root=None, texts=None,
                    blocks=None):
    """Why nothing was signed, what to do, and the brief, between marker lines
    so the agent can pass it on unchanged. texts maps each item's path to its
    staged text. The saved brief goes on with the lines each item needs from
    those texts. The printed brief leaves them out: the agent running this
    call wrote the texts and needs no copy. blocks maps each path to its
    verbatim blocks, which the saved brief shows as placeholders."""
    brief = cold_read_brief(token, items, root)
    files = brief_files(items, texts or {}, blocks, token)
    saved = brief + "\n" + files if files else None
    if files:
        brief += "\n\n" + BRIEF_FILES_NOTE
    print(f"prose: {len(items)} text(s) here need a cold read before signing (step 5 of the "
          "pass). Nothing is signed, and the token is kept.\n", file=stream)
    print("Give a new agent, one that has not seen this conversation, only the path on the "
          "'Brief file:' line below, telling it to read that file and follow it; don't copy the "
          f"brief into its prompt, or add to it. Save its report to {REPORT_FILE}, "
          "outside the commit. Fix each place it names with the first fix that works (cut, move, "
          "reword: rules.md step 4), and restage. Then answer every finding "
          f"in {DISPOSITIONS_FILE}: its first line '{dispositions_header(token)}', then one "
          "line per finding, '<n>. fixed' once you changed the item it is in, or "
          "'<n>. kept (asked): <why>' once a person chose to keep it. Answer every item's "
          "understood line there too: 'Item <n>: matches' when it says what you meant, "
          "'Item <n>: fixed' once you changed the item so that it reads as you meant, or "
          "'Item <n>: kept (asked): <why>' once a person chose to keep it. Then run:\n",
          file=stream)
    print(f"  {next_command}\n", file=stream)
    opening, closing = carrier().mark(token)
    if opening in (saved or brief):
        print(f"The brief shows text copied unchanged from its source between {opening} and "
              f"{closing}, for context. Do not reword what is between the marks: a reworded copy "
              "no longer matches its source. The signing call drops a finding about that text "
              "alone, so it needs no answer.\n", file=stream)
    # The directory compact.brief_dir names too: prose/briefs beside the
    # pass tokens, in the repository's git directory, or in prose's state
    # home outside a repository. Any agent in the repository can read it.
    compactor().print_brief("cold-read brief", brief, pass_dir(root).parent / "briefs",
                            "cold-read", stream, saved)


# What a report and a dispositions file must look like, for their refusals.
REPORT_FORM = ("After its first line, a report holds only findings, each 'Finding <n>, item "
               "<item>, <stopped, reread, guessed or could not tell why>: «<the exact words>» "
               "<what was guessed or missing>', numbered from 1, with any more of it on indented lines below; "
               "'Item <item>: read straight through.' lines; and 'Item <item>, understood: "
               "<what the item says>' lines. Every item gets findings or the straight-through "
               "line, never both, and exactly one understood line. Ask the cold reader for its "
               "report in that form; don't reword it yourself.")
DISPOSITIONS_FORM = ("After its first line, a dispositions file holds one line per finding: "
                     "'<n>. fixed', or '<n>. kept (asked): <the reason, on one line>' once a "
                     "person chose to keep it; and one line per item, answering its understood "
                     "line: 'Item <n>: matches', 'Item <n>: fixed', or 'Item <n>: kept (asked): "
                     "<the reason, on one line>' once a person chose to keep it.")
FINDING = re.compile(r"Finding ([0-9]+), item ([0-9]+), (stopped|reread|guessed|could not tell why): "
                     r"«([^«»]*)»(.*)")
STRAIGHT = re.compile(r"Item ([0-9]+): read straight through\.?")
UNDERSTOOD = re.compile(r"Item ([0-9]+), understood: (.*\S.*)")
# kept without "(asked)" is read, so that its refusal can name the finding.
DISPOSITION = re.compile(r"([0-9]+)\. (?:(fixed)|kept( \(asked\))?:(.*))")
# The answer to an item's understood line. kept without "(asked)" is read too,
# so that its refusal can name the line.
UNDERSTOOD_ANSWER = re.compile(r"Item ([0-9]+): (?:(matches)|(fixed)|kept( \(asked\))?:(.*))")


class Finding(NamedTuple):
    number: int
    item: int
    quote: str
    missing: str


def item_changed(old, new, spans, above=True):
    """Whether an item differs in new from old, the text when its brief was
    printed: a line of it changed or removed, or a line added inside it or
    directly above or below it. spans are its (first, last) line numbers in
    old, counted from 1, both included; with none, the whole text is the item, as for a post. With above
    false, a line added directly above a span does not count."""
    if not spans:
        return old != new
    # Lines as git counts them, so the spans' numbers hold. No autojunk: it
    # would treat a doc's many blank lines as junk and report them changed.
    matcher = difflib.SequenceMatcher(None, old.split("\n"), new.split("\n"), autojunk=False)
    for tag, start, end, _, _ in matcher.get_opcodes():
        for first, last in spans:
            # start and end index old's lines from 0; an insert has start == end.
            if tag == "insert" and first - (1 if above else 0) <= start <= last:
                return True
            if tag in ("replace", "delete") and start < last and end >= first:
                return True
    return False


def read_in(path: str, text: str,
            spans: "list[tuple[int, int]]") -> "list[tuple[int, int, bool]]":
    """The (first, last, above) triples of text that an item with these spans
    is judged in. For a doc passage, they are the lines the brief copies with
    it, so a fix anywhere there counts, such as on another line of a
    sentence that runs over several; otherwise they are its spans. above
    says whether a line added directly above counts: not when the lines
    start at a heading, since a line added there joins the section before."""
    if not path or kind_of(path) == "comment":
        return [(first, last, True) for first, last in spans]
    lines = text.replace("\r", "").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if not lines:
        return [(first, last, True) for first, last in spans]
    headings = {number for number, _ in _headings(lines, _heading_pattern(path))}
    return [(start, end, start not in headings) for first, last in spans
            for start, end in _section(lines, (max(1, min(first, len(lines))),
                                               max(1, min(last, len(lines)))), path)]


def quote_removed(quote: str, old: str, new: str) -> bool:
    """Whether a finding's quoted words were in old, the item's file when
    its brief was printed, and are gone from new, the file as it is
    signed. The brief shows each
    passage inside its section, so a reader can quote an unchanged line
    beside the item's spans, and editing those words fixes the finding.
    Runs of whitespace match any run, so a quote may cross a line break,
    and a quote that starts or ends with a letter or digit matches only
    whole words: «x» is not found in "text"."""
    pattern = _quote_pattern(quote)
    return bool(re.search(pattern, old)) and not re.search(pattern, new)


def _quote_pattern(quote: str) -> str:
    """The pattern that finds a finding's quote in a text. Runs of
    whitespace match any run, so a quote may cross a line break, and a quote
    that starts or ends with a letter or digit matches only whole words."""
    words = quote.split()
    # A quote may leave out the `>` that starts each line of a block quote.
    pattern = r"\s+(?:>\s*)*".join(map(re.escape, words))
    if re.match(r"\w", words[0]):
        pattern = r"(?<!\w)" + pattern
    if re.search(r"\w$", words[-1]):
        pattern += r"(?!\w)"
    return pattern


def quotes_only_carried(quote: str, text: str, runs: "list[tuple[int, int]]", path: str,
                        spans: "list[tuple[int, int]]") -> bool:
    """Whether a finding's quoted words are in its item's carried text and
    not in the text the item has to judge. text is the item's file, or its
    post, as the brief showed it, and runs its carried runs. The item's
    carried text is what the brief copied with it (read_in)."""
    if not runs:
        return False
    carried = carrier()
    ranges = read_in(path, text, spans) or [(1, text.count("\n") + 1, True)]
    beside = [run for first, last, _ in ranges for run in carried.within(text, first, last, runs)]
    to_judge = carried.written(text, runs)
    if spans:
        to_judge = [span for first, last in spans
                    for span in carried.within(text, first, last, to_judge)]
    found = [match.span() for match in re.finditer(_quote_pattern(quote), text)]
    return any(start <= first and last <= end for first, last in found for start, end in beside) \
        and not any(first < end and last > start for first, last in found
                    for start, end in to_judge)


def _read_text(path, what):
    try:
        # utf-8-sig: an editor's byte order mark is not part of the first line.
        return pathlib.Path(path).read_bytes().decode("utf-8-sig", errors=TEXT_ERRORS)
    except OSError as error:
        raise Refused(f"cannot read the {what} {path}: {error.strerror or error}")


KEPT = "Nothing is signed, and the token is kept."


class ColdReport(NamedTuple):
    """A cold reader's report: its findings, and the text of each item's
    understood line, {item number: text}."""
    findings: list
    understood: dict


def read_cold_report(path, token, count):
    """The ColdReport at path, for a brief of count items. Refused unless its
    first non-blank line is the brief's header, every other line is in the
    brief's form (REPORT_FORM), and every item has one understood line."""
    lines = _nonblank(_read_text(path, "cold-read report"))
    header = cold_read_header(token)
    if not lines or lines[0].strip() != header:
        raise Refused(f"the cold-read report {path} does not start with '{header}', the line the "
                      f"brief asks the cold reader to write first. {KEPT}")
    if len(lines) < 2:
        raise Refused(f"the cold-read report {path} holds only its first line, and no report. "
                      f"{KEPT}")
    findings, straight, understood, last = [], [], [], None

    def refuse(problem):
        raise Refused(f"the cold-read report {path} {problem}. {REPORT_FORM} {KEPT}")

    for line in lines[1:]:
        found = FINDING.fullmatch(line.strip())
        through = STRAIGHT.fullmatch(line.strip())
        saw = UNDERSTOOD.fullmatch(line.strip())
        if found:
            number, item, _, quote, missing = found.groups()
            # A quote may take in the marks the brief put around carried text.
            for mark in carrier().mark(token):
                quote = quote.replace(mark, "")
            findings.append(Finding(int(number), int(item), quote, missing.strip()))
            last = "finding"
        elif through:
            straight.append(int(through.group(1)))
            last = None
        elif saw:
            understood.append([int(saw.group(1)), saw.group(2).strip()])
            last = "understood"
        elif line[:1].isspace() and last == "finding":
            previous = findings[-1]
            findings[-1] = previous._replace(missing=f"{previous.missing} {line.strip()}".strip())
        elif line[:1].isspace() and last == "understood":
            understood[-1][1] = f"{understood[-1][1]} {line.strip()}".strip()
        else:
            refuse(f"has a line prose cannot read: {line.strip()!r}")
    for index, finding in enumerate(findings, start=1):
        if finding.number != index:
            refuse(f"numbers finding {index} as {finding.number}; findings are numbered "
                   "from 1, in order")
        if not 1 <= finding.item <= count:
            refuse(f"puts finding {index} in item {finding.item}, but the brief has items 1 "
                   f"to {count}")
        if not finding.quote.strip():
            refuse(f"quotes no words in finding {index}")
        if not finding.missing:
            refuse(f"does not say, in finding {index}, what was guessed or missing")
    for item in range(1, count + 1):
        times = straight.count(item)
        with_findings = any(finding.item == item for finding in findings)
        if times > 1 or (times and with_findings):
            refuse(f"says item {item} was read straight through "
                   + ("twice" if times > 1 else "and also reports findings in it"))
        if not times and not with_findings:
            refuse(f"says nothing about item {item}")
    for item in straight + [item for item, _ in understood]:
        if not 1 <= item <= count:
            refuse(f"names item {item}, but the brief has items 1 to {count}")
    said = {}
    for item, text in understood:
        if item in said:
            refuse(f"says what it understood of item {item} twice")
        said[item] = text
    for item in range(1, count + 1):
        if item not in said:
            refuse(f"does not say what it understood of item {item}: every item gets one "
                   f"'Item {item}, understood: <what the item says>' line, whether it has "
                   "findings or was read straight through")
    return ColdReport(findings, said)


class Kept(NamedTuple):
    """A finding's answer when it was kept: the reason, and whether the
    dispositions file says a person was asked."""
    reason: str
    asked: bool


def read_dispositions(path, token, findings, items, dropped=()):
    """({finding number: None for fixed, or Kept}, {item number: "matches",
    "fixed" or Kept}): an answer to each finding, and to the understood line
    of each item number in items. Refused unless the file at path starts with this token's
    dispositions header and answers each of them exactly once. An answer to a
    finding whose number is in dropped is ignored."""
    lines = _nonblank(_read_text(path, "dispositions file"))
    header = dispositions_header(token)
    if not lines or lines[0].strip() != header:
        raise Refused(f"the dispositions file {path} does not start with '{header}', which "
                      f"binds it to this pass's cold read. {KEPT}")
    answers, numbers = {}, {finding.number for finding in findings}
    understood, wanted = {}, set(items)
    for line in lines[1:]:
        saw = UNDERSTOOD_ANSWER.fullmatch(line.strip())
        if saw:
            item, matches, fixed, asked, reason = (int(saw.group(1)), saw.group(2),
                                                   saw.group(3), saw.group(4), saw.group(5))
            if item not in wanted:
                raise Refused(f"the dispositions file {path} answers the understood line of "
                              f"item {item}, which the report does not have. {KEPT}")
            if item in understood:
                raise Refused(f"the dispositions file {path} answers the understood line of "
                              f"item {item} twice. {KEPT}")
            if not matches and not fixed and not reason.strip():
                raise Refused(f"the dispositions file {path} keeps the understood line of item "
                              f"{item} without a reason; write it after 'kept (asked):'. {KEPT}")
            understood[item] = matches or fixed or Kept(reason.strip(), bool(asked))
            continue
        found = DISPOSITION.fullmatch(line.strip())
        if not found:
            raise Refused(f"the dispositions file {path} has a line prose cannot read: "
                          f"{line.strip()!r}. {DISPOSITIONS_FORM} {KEPT}")
        number, fixed, asked, reason = (int(found.group(1)), found.group(2), found.group(3),
                                        found.group(4))
        if number in dropped:
            continue
        if number not in numbers:
            raise Refused(f"the dispositions file {path} answers finding {number}, which the "
                          f"report does not have. {KEPT}")
        if number in answers:
            raise Refused(f"the dispositions file {path} answers finding {number} twice. {KEPT}")
        if not fixed and not reason.strip():
            raise Refused(f"the dispositions file {path} keeps finding {number} without a "
                          f"reason; write it after 'kept (asked):'. {KEPT}")
        answers[number] = None if fixed else Kept(reason.strip(), bool(asked))
    missing = sorted(numbers - set(answers))
    if missing:
        raise Refused(f"the dispositions file {path} does not answer finding"
                      f"{'s' if len(missing) > 1 else ''} {', '.join(map(str, missing))}; every "
                      f"finding is answered once, fixed or kept. {KEPT}")
    missing = sorted(wanted - set(understood))
    if missing:
        raise Refused(f"the dispositions file {path} does not answer the understood line of "
                      f"item{'s' if len(missing) > 1 else ''} {', '.join(map(str, missing))}; "
                      "every item's understood line is answered once: 'Item <n>: matches' when "
                      "it says what you meant, 'Item <n>: fixed' once you changed the item, or "
                      f"'Item <n>: kept (asked): <why>'. {KEPT}")
    return answers, understood


def check_cold_read(token, record, report, dispositions, current):
    """Raises Refused unless the report answers the brief recorded for this token;
    every finding and every item's understood line has a disposition; each
    one marked fixed is in an item that has changed since the brief (for a
    doc passage, anywhere in the section it is read in), or, for a finding,
    its quoted words are gone from the item's file; and each one kept says
    a person was asked. A finding about carried text alone is dropped, by
    the runs the brief was made with.
    current(path) gives a file's text as it is signed; a post's path is "",
    and current gives the post's text. Returns a ColdResult."""
    brief = record.get("cold")
    if not brief:
        raise Refused(f"no cold-read brief was printed for pass token {token}, so there is no "
                      "report to check. Run the signing call without --cold-read to print one. "
                      + KEPT)
    paths, texts, spans = brief["items"], brief["texts"], brief["spans"]
    reported, understood = read_cold_report(report, token, len(paths))
    # A version of prose that knew no carried text recorded no runs.
    runs = brief.get("carried", {})
    findings = [finding for finding in reported if not quotes_only_carried(
        finding.quote, texts[paths[finding.item - 1]], runs.get(paths[finding.item - 1], []),
        paths[finding.item - 1], spans[finding.item - 1])]
    dropped = {finding.number for finding in reported} - {finding.number for finding in findings}
    if not dispositions:
        raise Refused(f"the cold-read report has {len(findings)} finding(s) and "
                      f"{len(understood)} understood line(s), and each needs an answer: pass "
                      f"--dispositions <file>. {DISPOSITIONS_FORM} Its first line is "
                      f"'{dispositions_header(token)}'. {KEPT}")
    answers, said = read_dispositions(dispositions, token, findings, understood, dropped)
    now = {}

    def current_text(item):
        path = paths[item - 1]
        if path not in now:
            now[path] = current(path)
        return texts[path], now[path]

    def unchanged(item):
        old, new = current_text(item)
        return not (item_changed(old, new, spans[item - 1])
                    or any(item_changed(old, new, [(first, last)], above=above)
                           for first, last, above in read_in(paths[item - 1], old,
                                                             spans[item - 1])))

    def quote_kept(finding):
        return not quote_removed(finding.quote, *current_text(finding.item))

    for finding in findings:
        if (answers[finding.number] is None and unchanged(finding.item)
                and quote_kept(finding)):
            raise Refused(f"finding {finding.number} is marked fixed, but item {finding.item}, in "
                          f"{paths[finding.item - 1] or 'the post'}, has not changed since the "
                          f"brief was printed, and the words it quotes were not edited out of "
                          f"that file. Fix it, or keep it with a reason. {KEPT}")
    for item, answer in sorted(said.items()):
        if answer == "fixed" and unchanged(item):
            raise Refused(f"the understood line of item {item} is marked fixed, but item {item}, "
                          f"in {paths[item - 1] or 'the post'}, has not changed since the brief "
                          f"was printed. Fix it, or keep it with a reason. {KEPT}")
    kept = [finding for finding in findings if answers[finding.number] is not None]
    unasked = [finding for finding in kept if not answers[finding.number].asked]
    kept_items = [item for item, answer in sorted(said.items()) if isinstance(answer, Kept)]
    unasked_items = [item for item in kept_items if not said[item].asked]
    if unasked or unasked_items:
        raise Refused(unasked_refusal(token, unasked, paths, answers, report, dispositions,
                                      [(item, understood[item], said[item])
                                       for item in unasked_items]))
    return ColdResult(len(findings) - len(kept), len(kept), len(said),
                      sum(answer == "fixed" for answer in said.values()), len(kept_items))


class ColdResult(NamedTuple):
    """A checked cold read: how many findings were fixed and how many kept;
    how many items it covered, and how many of their understood lines were
    fixed and how many kept."""
    fixed: int
    kept: int
    items: int
    understood_fixed: int
    understood_kept: int


def unasked_refusal(token, unasked, paths, answers, report, dispositions, items=()):
    """The refusal of findings and understood lines kept without a person
    being asked: each one, what to ask, and, for an agent that cannot ask,
    what to hand back. items holds (item number, understood line, Kept) for each
    understood line kept without a person asked."""
    kinds = [f"{count} {kind}(s)" for count, kind in ((len(unasked), "finding"),
                                                      (len(items), "understood line")) if count]
    lines = [f"{' and '.join(kinds)} are kept, and no person was asked about them. Nothing "
             f"is signed, and the token is kept: {token}, unspent, lasts {PASS_LIFETIME // 3600} "
             "hours from its first call.", ""]
    for finding in unasked:
        lines += [f"Finding {finding.number}, in {paths[finding.item - 1] or 'the post'}: "
                  f"«{finding.quote}»",
                  f"  The cold reader: {finding.missing}",
                  f"  Kept, because: {answers[finding.number].reason}"]
    for item, line, answer in items:
        lines += [f"Item {item}, in {paths[item - 1] or 'the post'}, understood: {line}",
                  f"  Kept, because: {answer.reason}"]
    lines += ["", "Ask a person about each, one question per finding or understood line, with "
              "two options: \"Keep as is\" makes its line '<n>. kept (asked): <reason>' (for an "
              "understood line, 'Item <n>: kept (asked): <reason>'); \"Fix it\" means cut, "
              "move or reword the passage, whichever works first (and restage it, for a commit) and make its line '<n>. fixed' (or "
              "'Item <n>: fixed'). Then run the signing call again.",
              "If you cannot ask (a subagent, a background job, no picker), don't sign and don't "
              "commit: leave the change staged, and put this message in your result for "
              "whoever holds it, with the report "
              f"{pathlib.Path(report).resolve()}, the dispositions file "
              f"{pathlib.Path(dispositions).resolve()} and the token."]
    return "\n".join(lines)


def record_brief(token, items, texts, root=None, bases=None):
    """Add the brief just printed to the token's record: each item's file ("" for
    a post) and line spans; each file's text as the cold reader was given
    it, which a fixed finding's item is compared with; its carried runs; and
    bases, the base spec each delta was compared with, so that the call that
    checks the report uses the same comparison. A brief printed again
    replaces it."""
    path = pass_dir(root) / token
    record = json.loads(path.read_text(encoding="utf-8"))
    record["cold"] = {"items": [item.path for item in items], "texts": texts,
                      "spans": [[list(span) for span in item.spans] for item in items],
                      "carried": {item.path: [list(run) for run in item.carried]
                                  for item in items},
                      "bases": bases or {}}
    draft = path.parent / f".{token}.{os.getpid()}"
    with open(draft, "w", encoding="utf-8") as handle:
        json.dump(record, handle)
    os.replace(draft, path)


def read_staged(path: str, root: str) -> str:
    """The staged text of the file at path. The path is matched as the index
    spells it, whatever core.precomposeUnicode says: on, git would rewrite a
    decomposed name the diff printed, and find no such entry."""
    return git(["-c", "core.precomposeUnicode=false", "show", f":0:{path}"], root)


def staged_text(path: str, root: str) -> str:
    """The staged text of the file at path, or "" when none is staged. A
    doc's verbatim blocks are blanked: the cold reader never sees them."""
    try:
        text = read_staged(path, root)
    except Refused:
        return ""
    return mask_verbatim(path, text)


def staged_blocks(path, root):
    """The staged doc's verbatim blocks as (first, last) line pairs; none for
    a file that is not a doc or is not staged."""
    if not is_doc(path):
        return []
    try:
        text = read_staged(path, root)
    except Refused:
        return []
    return verbatim_blocks(path, text) if "prose:verbatim" in text else []


def refuse_unbriefed(cold, record):
    """Refused when a file with a changed comment or doc passage now was in
    none of the recorded brief's items: it was staged after the brief, and no
    cold reader saw it. Fixes inside the files the brief named are allowed,
    since each token takes one cold read. A record with no brief is left to
    check_cold_read's refusal."""
    brief = record.get("cold")
    if not brief:
        return
    unread = sorted({item.path for item in cold} - set(brief["items"]))
    if unread:
        raise Refused(f"{', '.join(unread)} {'has' if len(unread) == 1 else 'have'} a changed "
                      "comment or doc passage that the cold-read brief did not name, so no cold "
                      "reader saw it. Run the signing call without --cold-read to print a new "
                      "brief that covers it, and pass that brief's report. " + KEPT)


def pass_record(token, root=None):
    """The record of a token redeem_pass has already accepted."""
    return json.loads((pass_dir(root) / token).read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Re-signing a tree already signed
# ---------------------------------------------------------------------------

# A signing call that checks a cold read and signs records the result for the
# staged tree, so that a later token's signing call on the same tree, as when
# only the message changed, reuses it instead of reading the files cold again.
# Results older than this are deleted to keep the directory small; a result's
# age never decides whether it is reused.
COLD_RESULT_LIFETIME = 7 * 24 * 60 * 60
TREE = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def cold_results_dir(root=None):
    """Where signed cold reads' results live: prose/cold-reads, beside the
    pass tokens."""
    return pass_dir(root).parent / "cold-reads"


def staged_tree(root):
    """The full hash of the tree `git write-tree` makes of the index now."""
    return git(["write-tree"], root).strip()


def _items_record(items):
    """ColdItems as a result records them, in JSON's types: each item's
    description, goals, file and line spans, and its file's carried runs when
    it has any."""
    return [[item.where, list(item.goals), item.path, [list(span) for span in item.spans]]
            + ([[list(run) for run in item.carried]] if item.carried else [])
            for item in items]


def save_cold_result(tree, items, result, root=None):
    """Record result, the ColdResult of a cold read just signed, for this
    staged tree and the cold items it listed."""
    results = _private_dir(cold_results_dir(root))
    _prune(results, COLD_RESULT_LIFETIME, time.time())
    draft = results / f".{tree}.{os.getpid()}"
    try:
        with open(draft, "w", encoding="utf-8") as handle:
            json.dump({"tree": tree, "items": _items_record(items), "result": list(result)},
                      handle)
        os.replace(draft, results / tree)
    finally:
        draft.unlink(missing_ok=True)


def reusable_cold_result(tree, items, root=None):
    """The ColdResult a signing call recorded for exactly this staged tree
    and these cold items, with their goals and spans; None when there is no
    such record, or it cannot be read."""
    if not TREE.fullmatch(tree):
        return None
    try:
        record = json.loads((cold_results_dir(root) / tree).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict) or record.get("tree") != tree \
            or record.get("items") != _items_record(items):
        return None
    result = record.get("result")
    if not isinstance(result, list) or len(result) != len(ColdResult._fields) \
            or not all(type(count) is int and count >= 0 for count in result):
        return None
    return ColdResult(*result)


# ---------------------------------------------------------------------------
# The first-write gate
# ---------------------------------------------------------------------------

# The file-writing tools. The gate blocks a session's first call to any of
# them, whatever the file (Adam, 2026-09-30).
FILE_TOOLS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path",
              "NotebookEdit": "notebook_path"}


def gated_call(payload):
    """What this tool call writes that the gate stops, such as "this Write
    of README.md", or None: any file write, a gh post, or a GitHub MCP call
    with a body."""
    tool = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    if tool == "Bash":
        command = tool_input.get("command")
        if not isinstance(command, str):
            return None
        return "this gh post" if any(posts_in(payload, "claude")) else None
    if GITHUB_MCP.match(tool):
        return f"this post through {tool}" if any(posts_in(payload, "claude")) else None
    if tool in FILE_TOOLS:
        path = tool_input.get(FILE_TOOLS[tool])
        return f"this {tool} of {path}" if isinstance(path, str) and path.strip() else f"this {tool}"
    return None


def hook_gate(raw):
    """(exit code, message) for one gate call: 2 and why, to block a
    session's first file write or post before a first call has run in it;
    otherwise 0. Any failure of the gate's own allows the call."""
    try:
        payload = json.loads(raw)
        session = payload.get("session_id") if isinstance(payload, dict) else None
        if not isinstance(session, str) or not session:
            return 0, ""
        # The mark first: a marked session does nothing else.
        try:
            session_mark(session).stat()
            return 0, ""
        except FileNotFoundError:
            pass
        what = gated_call(payload)
        if not what:
            return 0, ""
    except Exception:
        return 0, ""
    missing = f"{READER_MISSING}; until then a first call that names gh is blocked too.\n\n" \
        if post_reader is None else ""
    return 2, missing + (
        f"prose: blocked {what}, this session's first file write or post, because prose's "
        "first call has not run in this session. Run it now, with the reasons a reader opens "
        "the text you are writing, most probable first. It prints the rules to write by:\n\n"
        f"  {_prose_command()} start --goals '<goal; goal>' --session {shlex.quote(session)}\n\n"
        "Then retry. This gate stays open for the rest of the session.\n"
    )


# ---------------------------------------------------------------------------
# Reader goals for each listed file
# ---------------------------------------------------------------------------

# The row of rules.md's reader table that gives each kind of listed file its
# default goals, named by the start of the row's first cell.
KIND_ROWS = {"comment": "Code comment", "string": "YAML prose string", "readme": "README",
             "spec": "Spec", "doc": "Other doc"}


def kind_of(path: str) -> str:
    """The reader-table kind of a listed file: a spec, a README, another doc,
    or code, whose listed prose is its comments."""
    if not is_doc(path):
        return "comment"
    pure = pathlib.PurePosixPath(path.rstrip())
    if SPEC_DIRS & set(pure.parts[:-1]):
        return "spec"
    return "readme" if pure.name.split(".")[0].upper() == "README" else "doc"


def kind_default(kind):
    """(row label, who reads it, goals) from rules.md's reader table for this
    kind. Refused when the table has no such row: the default is printed from
    the table, so the table is its only copy."""
    want = KIND_ROWS[kind]
    lines = read_rules()[0].split("\n")
    for line, fenced in zip(lines, _fenced_lines(lines)):
        if fenced or not line.lstrip().startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 3 and cells[0].startswith(want) and parse_goals(cells[2]):
            return cells[0], cells[1], tuple(parse_goals(cells[2]))
    raise Refused(f"{RULES}: the reader table in '## The pass' has no '| {want} | <who> | "
                  f"<goal; goal> |' row, which gives the default reader goals for that kind of file")


class GoalRule(NamedTuple):
    """Reader goals for the listed files a pattern matches. where says who
    gave them: --goals-for, or the goals file and line."""
    pattern: str
    goals: tuple
    where: str


def _glob_regex(pattern):
    """(regex, directories only) for a gitignore-style pattern over
    repository-relative paths.

    `*` and `?` stay inside one path segment, `[...]` is a character class
    (`[!...]` negated), a backslash makes the next character literal, and `**` as a
    whole segment spans any number of segments. A leading `/` anchors the
    pattern at the root, as does a `/` in its middle; without one it matches
    at any depth (`*.md`). A trailing `/` means it matches directories only,
    and trailing blanks are dropped unless escaped. POSIX classes such as
    `[[:digit:]]` are not supported; `[0-9]` is."""
    body = _unpadded(pattern[1:] if pattern.startswith("/") else pattern)
    directory = body.endswith("/") and not body.endswith("\\/")
    core = body[:-1] if directory else body
    anchored = pattern.startswith("/") or "/" in core
    out = [] if anchored else ["(?:[^/]*/)*"]
    i = 0
    while i < len(core):
        char = core[i]
        if char == "\\" and i + 1 < len(core):
            out.append(re.escape(core[i + 1]))
            i += 2
            continue
        if char == "*":
            end = i
            while end < len(core) and core[end] == "*":
                end += 1
            whole = end - i >= 2 and (i == 0 or core[i - 1] == "/") \
                and (end == len(core) or core[end] == "/")
            if whole and end == len(core):
                out.append(".*")
            elif whole:
                out.append("(?:[^/]*/)*")
                end += 1
            else:
                out.append("[^/]*")
            i = end
            continue
        if char == "?":
            out.append("[^/]")
        elif char == "[":
            start = i + 1
            if core[start:start + 1] in ("!", "^"):
                start += 1
            close = core.find("]", start + 1 if core[start:start + 1] == "]" else start)
            if close == -1:
                out.append(re.escape(char))
            else:
                negated = start > i + 1
                members = core[start:close].replace("\\", "\\\\").replace("[", "\\[")
                out.append("(?!/)[" + ("^" if negated else "") + members + "]")
                i = close + 1
                continue
        else:
            out.append(re.escape(char))
        i += 1
    return re.compile("".join(out)), directory


def _unpadded(body):
    """The pattern without the trailing blanks gitignore ignores: those not
    escaped with a backslash."""
    return re.sub(r"(?<!\\)[ \t]+$", "", body)


def _literals(pattern):
    """How many characters of the pattern match only themselves: its length
    less the leading `/`, the wildcards and the character classes, with an
    escaped character counted once."""
    body = _unpadded(pattern[1:] if pattern.startswith("/") else pattern)
    body = re.sub(r"\\(.)", "x", body)
    return len(re.sub(r"\[[!^]?\]?[^\]]*\]|[*?]", "", body))


def _exact(rule, path):
    """True when the rule names this path itself, written plainly or with
    its glob characters escaped, with or without the trailing blanks that
    gitignore drops."""
    body = rule.pattern[1:] if rule.pattern.startswith("/") else rule.pattern
    return any(path in (form, re.sub(r"\\(.)", r"\1", form)) for form in (body, _unpadded(body)))


def _specificity(rule, path):
    """How specific a rule is for a path it matches: an exact path first,
    then the pattern with more literal characters."""
    return (_exact(rule, path), _literals(rule.pattern))


def matches(rule, path):
    """True when the rule names the path, or, as in gitignore, matches it or
    a directory above it. A directories-only pattern (`docs/`) matches only
    the directories above it."""
    if _exact(rule, path):
        return True
    regex, directories_only = _glob_regex(rule.pattern)
    parts = path.split("/")
    above = ["/".join(parts[:end]) for end in range(1, len(parts))]
    return any(regex.fullmatch(name) for name in above + ([] if directories_only else [path]))


def as_pattern(path):
    """A pattern that names exactly this path, as a refusal suggests it for a
    goals file: its glob characters, a colon before a blank, a leading `#`,
    `!` or blank, and a trailing blank are escaped, so the line reads back
    as this path."""
    escaped = re.sub(r"([\\*?\[]|:(?=[ \t]))", r"\\\1", path)
    escaped = re.sub(r"([ \t])$", r"\\\1", escaped)
    return "\\" + escaped if escaped[:1] in ("#", "!", " ", "\t") else escaped


def goal_rule(pattern, goals_text, where):
    """A GoalRule from one --goals-for or goals-file line; refused when the
    pattern or the goals are empty, or the pattern is a negation."""
    goals = parse_goals(goals_text)
    if not pattern.strip():
        raise Refused(f"{where}: an empty pattern. Give a path or a pattern such as 'docs/**'")
    if pattern.startswith("!"):
        raise Refused(f"{where}: '{pattern}' is a negation, which reader goals do not take. "
                      f"Give the files that need other goals a narrower pattern or their path")
    if not goals:
        raise Refused(f"{where}: no reader goals for '{pattern}'. List them, most probable "
                      f"first, separated by ';'")
    try:
        _glob_regex(pattern)
    except re.error as error:
        raise Refused(f"{where}: '{pattern}' cannot be read as a pattern ({error}). Fix it, "
                      f"or name the file by its path")
    return GoalRule(pattern, tuple(goals), where)


# The pattern runs to the first colon followed by a blank that no backslash
# escapes.
GOALS_LINE = re.compile(r"^((?:\\.|[^\\])+?):[ \t]+(\S.*)$")


def goals_file_lines(path):
    """(line number, line) for each line of a goals file that holds goals,
    stripped. Blank lines and lines starting with `#` are skipped."""
    try:
        # utf-8-sig: an editor's byte order mark is not part of the first line.
        text = pathlib.Path(path).read_bytes().decode("utf-8-sig")
    except OSError as error:
        raise Refused(f"could not read the goals file {path}: {error.strerror or error}")
    except UnicodeDecodeError as error:
        raise Refused(f"the goals file {path} is not valid UTF-8: {error}")
    for number, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if line and not line.startswith("#"):
            yield number, line


def read_goals_file(path):
    """The GoalRules in a goals file: one `pattern: goal; goal` line each,
    the pattern ending at the first colon followed by a space or tab, unless
    a backslash escapes the colon. Blank lines and lines starting with `#` are
    skipped."""
    rules = []
    for number, line in goals_file_lines(path):
        where = f"{path}:{number}"
        found = GOALS_LINE.match(line)
        if not found:
            raise Refused(f"{where}: expected 'pattern: goal; goal', got: {line}")
        rules.append(goal_rule(found.group(1), found.group(2), where))
    return rules


def text_goals(goals, goals_file, option="--goals-file"):
    """The reader goals of one text: the post `sign` is for, the text `start`
    precedes, or the message `check` signs. They come from --goals, or from a
    goals file holding what --goals would: one or more goals per line, separated by ';'. A line names no
    file, since the goals are for one text; blank and `#` lines are skipped,
    as in check's per-file goals file. Refused when both are given: goals are
    ordered, most probable first, and joining two lists would choose an order
    nobody gave. option is the file's option name, used only in the refusal."""
    if not goals_file:
        return parse_goals(goals)
    if goals.strip():
        raise Refused(f"reader goals were given twice, with --goals and {option}. Pass them "
                      "once, most probable first, with one of the two")
    found = parse_goals("\n".join(line for _, line in goals_file_lines(goals_file)))
    if not found:
        raise Refused(f"the goals file {goals_file} holds no reader goals. List the most probable "
                      f"reasons a reader opens this text, most probable first, one or more per line, "
                      f"separated by ';'")
    return found


def file_rules(goals_for, goals_file):
    """The GoalRules from the command line: each --goals-for in order, then
    the goals file's lines."""
    rules = [goal_rule(pattern, goals, "--goals-for") for pattern, goals in goals_for or ()]
    return rules + (read_goals_file(goals_file) if goals_file else [])


def assign_goals(items, rules):
    """([(item, rule or None)], [rules that match no listed file]).

    Each listed file gets the most specific rule that matches it, or None.
    Refused when two equally specific rules match one file with different
    goals: which one was meant cannot be told, and the fix is a narrower
    pattern or the file's exact path."""
    chosen, used = {}, set()
    for item in items:
        if item.path is None or item.path in chosen:
            continue
        found = [(_specificity(rule, item.path), index, rule)
                 for index, rule in enumerate(rules) if matches(rule, item.path)]
        used.update(index for _, index, _ in found)
        # A deleted doc has no reader, so no rule applies to it.
        if not found or item.deleted:
            chosen[item.path] = None
            continue
        best = max(rank for rank, _, _ in found)
        top = [rule for rank, _, rule in found if rank == best]
        if any(rule.goals != top[0].goals for rule in top):
            raise Refused(
                f"{item.path} matches equally specific reader goals that differ: "
                + "; ".join(f"'{rule.pattern}' ({rule.where})" for rule in top)
                + ". Give it its exact path, or one of them a narrower pattern")
        chosen[item.path] = top[0]
    assigned = [(item, chosen[item.path] if item.path is not None else None) for item in items]
    return assigned, [rule for index, rule in enumerate(rules) if index not in used]


def refuse_uncovered(assigned, unused=(), after_first_call=False):
    """Refused when a listed doc or spec has no reader goals. A deleted one
    has no reader, and code comments may go without: they get their kind's
    default. The refusal names the given goals that matched no listed file,
    since a typo there is the likeliest reason."""
    missing = [item.path for item, rule in assigned
               if item.path is not None and rule is None and not item.deleted
               and kind_of(item.path) != "comment"]
    if not missing:
        return
    if after_first_call:
        raise Refused(
            "these docs and specs had no reader goals when the first call ran: "
            + ", ".join(missing) + ". " + AGAIN.replace("--goals", "--goals and --goals-for"))
    suggestions = []
    for path in missing:
        label, who, goals = kind_default(kind_of(path))
        suggestions.append(f"  {as_pattern(path)}: {'; '.join(goals)}\n"
                           f"      (the default in the '{label}' row, read by {who})")
    raise Refused(
        "these docs and specs have no reader goals: " + ", ".join(missing) + ". A doc's "
        "reader is not the commit's reviewer. Name each one's goals, most probable first, "
        "with --goals-for <path or pattern> '<goal; goal>', or in a goals file passed as "
        "--goals-file <file>, one 'pattern: goal; goal' line each. The defaults for their "
        "kinds, from rules.md's reader table, as goals-file lines; adjust each to its "
        "document:\n\n" + "\n".join(suggestions) + "\n"
        + "".join(f"\n'{rule.pattern}' ({rule.where}) matches no listed file; is it a typo?"
                  for rule in unused))


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

GOALS_HELP = (
    "the most probable reasons a reader opens this text, most probable first, "
    'separated by ";", e.g. --goals "review the fix; check it is safe to merge"'
)


def parse_goals(text):
    """The reader goals, in the order given. The script cannot judge them;
    requiring them makes listing them part of the command."""
    return [goal.strip() for goal in re.split(r"[;\n]", text or "") if goal.strip()]


def require_goals(goals, what):
    if not goals:
        raise Refused(
            f"no reader goals, so no {what}. List the most probable reasons a reader "
            f"opens this text, most probable first, then order and cut the text against "
            f'them and pass them: --goals "review the fix; check it is safe to merge"'
        )


def print_goals(goals, stream=None, heading="Reader goals, most probable first. Order and cut "
                                            "the text against them:"):
    print(heading + "\n", file=stream)
    for number, goal in enumerate(goals, start=1):
        print(f"  {number}. {goal}", file=stream)
    print(file=stream)


def _read_stdin():
    return sys.stdin.buffer.read().decode("utf-8", errors=TEXT_ERRORS)


def _session(args):
    return args.session or os.environ.get(SESSION_ENV, "")


def main(argv=None):
    # sign writes its input back out; surrogateescape makes those the same
    # bytes it read.
    sys.stdout.reconfigure(encoding="utf-8", errors=TEXT_ERRORS)
    parser = argparse.ArgumentParser(description="List, sign and verify prose.")
    sub = parser.add_subparsers(dest="command", required=True)
    # The first call passes --goals, and gets the rules and a pass token; the
    # signing call passes --pass <token>.
    # start, check and sign all take goals and mark the session; only check
    # and sign redeem a token, so start refuses --pass.
    goal_args = argparse.ArgumentParser(add_help=False)
    goal_args.add_argument("--goals", default="", help=GOALS_HELP)
    goal_args.add_argument("--session", default="",
                           help=f"the agent session to mark as having run a first call "
                                f"(default: ${SESSION_ENV})")
    passing = argparse.ArgumentParser(add_help=False, parents=[goal_args])
    passing.add_argument("--pass", dest="token", default="",
                         help="the token a first call printed: sign with it")
    passing.add_argument("--cold-read", dest="report", default="",
                         help="with --pass: the file holding the cold reader's report, which "
                              "a changed comment, doc passage or post needs")
    passing.add_argument("--dispositions", default="",
                         help="with --cold-read: the file answering each of the report's "
                              "findings, fixed or kept with a reason")
    # check's --goals-file holds per-file goals. start's and sign's holds the
    # goals of the one text each is for, so those goals can stay off the
    # command line as well.
    text_goals_file = argparse.ArgumentParser(add_help=False)
    text_goals_file.add_argument("--goals-file", default="",
                                 help="a file holding the goals --goals would, one or more per "
                                      "line, separated by ';'; blank and '#' lines are skipped")
    sub.add_parser("start", parents=[goal_args, text_goals_file],
                   help="before writing: print the goals and the rules; signs nothing")
    p_check = sub.add_parser("check", parents=[passing],
                             help="list the staged prose; first call: the rules and a pass token; "
                                  "with --pass: the trailer")
    p_check.add_argument("-F", "--message-file", required=True,
                         help="the final commit message; - reads stdin")
    p_check.add_argument("--amend", action="store_true",
                         help="list against HEAD's parents, for git commit --amend")
    p_check.add_argument("--repo", default=".")
    p_check.add_argument("--goals-for", nargs=2, action="append", default=[],
                         metavar=("PATTERN", "GOALS"),
                         help="the reader goals for each listed file PATTERN matches, as for "
                              "--goals; repeatable, and the most specific match wins")
    p_check.add_argument("--goals-file", default="",
                         help="a file of 'pattern: goal; goal' lines, read like --goals-for")
    # The message's goals, kept off the command line as start's and sign's
    # --goals-file keeps theirs. check's --goals-file holds per-file goals,
    # so the message's file has its own option.
    p_check.add_argument("--message-goals-file", default="",
                         help="in place of --goals: a file holding the message's goals, one or "
                              "more per line, separated by ';'; blank and '#' lines are skipped")
    p_staged = sub.add_parser("verify-staged", help="exit 0 when a trailer line matches the index and stdin's message")
    p_staged.add_argument("line")
    p_staged.add_argument("--repo", default=".")
    p_verify = sub.add_parser("verify-commit", help="recompute a landed commit's Prose trailer")
    p_verify.add_argument("sha")
    p_verify.add_argument("--repo", default=".")
    p_sign = sub.add_parser("sign", parents=[passing, text_goals_file],
                            help="first call: the rules and a pass token; with --pass: stdin "
                                 "with a signed footer")
    p_sign.add_argument("--defer-cold-read", action="store_true",
                        help="with --pass, for a pull request body posted inside a review "
                             "round: sign after the rules pass alone; its cold read is due "
                             "at the hand-back")
    p_sign.add_argument("--edits", default="", metavar="URL",
                        help="with --pass: the issue or pull request whose body the text "
                             "replaces; the cold read judges only what differs from the body "
                             "GitHub holds")
    sub.add_parser("verify-post", help="exit 0 when stdin's footer matches its text")
    p_hook = sub.add_parser("hook-post", help="the posting hook: payload on stdin")
    p_hook.add_argument("--host", default="")
    p_handback = sub.add_parser("hook-handback", help="after a call: the current-state pass "
                                                       "a hand-back starts, and the link lines "
                                                       "a new pull request lacks; payload on "
                                                       "stdin")
    p_handback.add_argument("--host", default="")
    sub.add_parser("hook-gate", help="the first-write gate: payload on stdin")
    # allow_abbrev=False: an abbreviation such as --paths would make the
    # split at `--` below misread the option's value as the file.
    p_compact = sub.add_parser("compact", allow_abbrev=False,
                               help="print the brief that compacts a doc to what is current; "
                                    "with --verify, check the result",
                               epilog="Files that might refer to the doc go after --, for the "
                                      "first call and every --verify.")
    p_compact.add_argument("file")
    p_compact.add_argument("--verify", action="store_true",
                           help="check the compacted file against the copy the first call saved")
    p_compact.add_argument("--review", action="store_true",
                           help="print the brief for the reviewer who judges each removal and "
                                "rewrite against the copy the first call saved")
    p_compact.add_argument("--abandon", action="store_true",
                           help="discard a compaction started on the file, and its records, so "
                                "the commit gate treats the file as ordinary again")
    p_compact.add_argument("--reviewed", default="", metavar="REPLY",
                           help="record the review as complete: the file holding the reviewer's "
                                "reply, whose findings --dispositions answers")
    p_compact.add_argument("--dispositions", dest="compact_dispositions", default="",
                           metavar="FILE",
                           help="with --reviewed: 'Change <n>: fixed' or 'Change <n>: kept: "
                                "<reason>' for each change with a lost or false finding")
    p_compact.add_argument("--answers", default="", metavar="FILE",
                           help="with --verify: the compactor's answers file, when it wrote it "
                                "somewhere other than the path the brief named")
    p_compact.add_argument("--paths-from", default="", metavar="FILE",
                           help="a file listing more such paths, one per line; - reads stdin")
    p_compact.add_argument("-0", dest="nul", action="store_true",
                           help="with --paths-from: the paths are separated by NUL, as "
                                "rg -l0 and find -print0 write them")
    p_cost = sub.add_parser("cost", help="rank what agents load before work: each skill's "
                                         "description, and each section of a doc loaded before "
                                         "work that could move to a linked file")
    p_cost.add_argument("--repo", default=".")
    # Paths after `--` are split off before parsing and are the referrers:
    # argparse before Python 3.12 cannot give a positional list the paths
    # after `--` once an option such as --verify follows the file.
    argv = list(sys.argv[1:] if argv is None else argv)
    tail = []
    if argv[:1] == ["compact"] and "--" in argv:
        at = argv.index("--")
        argv, tail = argv[:at], argv[at + 1:]
        # With no file before `--`, the first path after it is the file, as
        # in `compact -- -notes.md`; it is passed after a `--` of its own.
        valued = {"--paths-from", "--reviewed", "--dispositions", "--answers"}
        named = [arg for i, arg in enumerate(argv[1:], start=1)
                 if not arg.startswith("-") and argv[i - 1] not in valued]
        if not named and tail:
            argv, tail = argv + ["--", tail[0]], tail[1:]
    args = parser.parse_args(argv)
    # Referrers come only from after `--`, so a stray positional is an error
    # on every Python version.
    args.referrers = tail

    try:
        if getattr(args, "report", "") and not args.token:
            raise Refused("--cold-read goes with --pass, on the signing call")
        if getattr(args, "dispositions", "") and not getattr(args, "report", ""):
            raise Refused("--dispositions goes with --cold-read, the report its lines answer")
        if args.command == "start":
            # A warm-up before writing: the goals and the rules, and the
            # session mark that opens the gate. No token: each text still
            # gets its own first call, with its own reader's goals.
            goals = text_goals(args.goals, args.goals_file)
            require_goals(goals, "first call")
            read_rules()
            print_goals(goals)
            print_rules()
            mark_session(_session(args))
            print("\nWrite by these rules. This signs nothing: before each commit or post,")
            print("run its own first call, with the goals of that text's reader:\n")
            print(f"  A commit: {_prose_command()} check -F msg.txt --goals '<goals>' \\")
            print("              --goals-for '<doc path or pattern>' '<that doc's reader's goals>'")
            print(f"  A post:   {_prose_command()} sign --goals '<goals>'\n")
            return 0
        if args.command == "check":
            if args.message_file == "-":
                message = _read_stdin()
            else:
                # Bytes: read_text's universal newlines would hide a bare CR.
                message = pathlib.Path(args.message_file).read_bytes().decode("utf-8", errors=TEXT_ERRORS)
            goals = text_goals(args.goals, args.message_goals_file, "--message-goals-file")
            rules = file_rules(args.goals_for, args.goals_file)
            if args.token:
                goals, rules = redeem_pass(args.token, goals, "check", args.repo, rules)
            else:
                require_goals(goals, "pass token")
            # Read first: a rules file that cannot be printed, or a missing
            # result block, stops the check before it prints anything.
            read_rules()
            result_block()
            verbatim = Verbatim()
            items, flags, trailer = check(message, args.repo, args.amend, bool(args.token),
                                          verbatim)
            assigned, unused = assign_goals(items, rules)
            refuse_uncovered(assigned, unused, after_first_call=bool(args.token))
            compact = compactor()
            root = git(["rev-parse", "--show-toplevel"], args.repo).rstrip("\n")
            # A compaction is signed only when the bytes staged both passed
            # --verify and had their review completed with --reviewed.
            pending = compact.unverified(root, args.amend, pass_dir(args.repo))

            if args.token:
                record = pass_record(args.token, args.repo)
                bases = dict((record.get("cold") or {}).get("bases", {})) if args.report else {}
                cold = leave_out_carried(cold_items(assigned), root,
                                         commit_parents(root, args.amend), bases)
                result = None
                # A tree an earlier signing call signed after its cold read,
                # listed with the same items and goals, is signed again with
                # that read's result, as when only the message changed.
                tree = staged_tree(args.repo) if cold else ""
                earlier = None if args.report or not cold \
                    else reusable_cold_result(tree, cold, args.repo)
                # The cold read of a compacted file comes before its reviews,
                # so they check its fixes. While a compaction is unfinished,
                # a call without --cold-read still prints the brief; a call
                # with it, or with nothing to read cold, is refused.
                if pending and (args.report or not cold or earlier is not None):
                    raise Refused("; ".join(pending) + f"; the steps are in {compact.STEPS}")
                if earlier is not None:
                    result = earlier
                    understood = understood_counts(result.items, result.understood_fixed,
                                                   result.understood_kept)
                    trailer += (f"; cold read: {cold_counts(result.fixed, result.kept)}"
                                f"; understood: {understood}")
                elif args.report:
                    refuse_unbriefed(cold, record)
                    result = check_cold_read(args.token, record,
                                             args.report, args.dispositions,
                                             lambda path: staged_text(path, args.repo))
                    understood = understood_counts(result.items, result.understood_fixed,
                                                   result.understood_kept)
                    trailer += (f"; cold read: {cold_counts(result.fixed, result.kept)}"
                                f"; understood: {understood}")
                elif cold:
                    texts = {item.path: staged_text(item.path, args.repo) for item in cold}
                    blocks = {item.path: staged_blocks(item.path, args.repo) for item in cold}
                    record_brief(args.token, cold, texts, args.repo, bases)
                    if pending:
                        print("prose: the signing call with --cold-read will refuse until each "
                              "of these is done; fix what the cold reader finds first, so the "
                              "review checks it:\n")
                        for line in pending:
                            print(f"  {line}")
                        print(f"\n  The steps are in {compact.STEPS}.\n")
                    print_cold_read(args.token, cold, next_check(
                        args.token, args.message_file, args.amend, args.repo, REPORT_FILE,
                        DISPOSITIONS_FILE),
                        root=git(["rev-parse", "--show-toplevel"], args.repo).rstrip("\n"),
                        texts=texts, blocks=blocks)
                    return COLD_READ_NEEDED
                # Each staged file compacted with `prose compact` is named in
                # the trailer, so every clone's trigger sees the compaction,
                # however little it cut.
                compacted = compact.compacted_paths(root, args.amend, pass_dir(args.repo))
                if compacted:
                    trailer += "; compacted: " + ", ".join(compacted)
                # What was skipped as verbatim is named in the trailer, so a
                # reviewer sees that some text got no pass.
                trailer += verbatim.trailer()
                # The signing call prints only the result block. It is built
                # before the token is spent, so a block that cannot be built
                # leaves the token for the same call to run again.
                block = render_result([trailer])
                spend_pass(args.token, args.repo)
                if result is not None and earlier is None and cold:
                    # Only a tree this call signed after checking its read is
                    # recorded. A failure here costs only a later full read.
                    try:
                        save_cold_result(tree, cold, result, args.repo)
                    except OSError:
                        pass
                print_result(block)
                return 0
            print_goals(goals, heading=MESSAGE_GOALS)
            print_check(assigned, flags, unused,
                        "--message-goals-file" if args.message_goals_file else "--goals")
            if verbatim.files or verbatim.blocks:
                print("\nSkipped as verbatim, with no pass and no cold read; the trailer "
                      "says so:\n")
                for path in verbatim.files:
                    print(f"  {path}  (file)")
                for block in verbatim.blocks:
                    print(f"  {block}  (block)")
            # Every staged path, doc or not: a declaration in .gitattributes
            # makes any file current-state. The
            # triggers only advise, so a listing that fails skips them.
            try:
                # A merge is advised only on the paths it changed itself, the
                # ones its listing reads.
                parents = commit_parents(args.repo, args.amend)
                staged_paths = merge_paths(root, parents) if len(parents) > 1 \
                    else compact.changed_paths(root, args.amend)
            except (ValueError, Refused):
                staged_paths = []
            # The trigger needs the pass directory: a compaction that cut
            # little is found only through the completed-review records there.
            # The trigger only advises: an error in it warns, and the first
            # call goes on without the advice. The commit gate is separate.
            try:
                due = compact.due(staged_paths, root, pass_dir(args.repo))
            except Exception as error:  # noqa: BLE001 - any trigger bug only advises
                due = []
                print(f"prose: warning: the compaction trigger failed, so no compaction advice "
                      f"is given this time: {type(error).__name__}: {error}", file=sys.stderr)
            compact.print_due(due, _prose_command())
            # Measuring descriptions only advises, as the trigger does.
            try:
                described = compact.changed_descriptions(staged_paths, root, args.amend)
            except Exception as error:  # noqa: BLE001 - a bug here only advises
                described = ([], [])
                print(f"prose: warning: the skill descriptions could not be measured this time: "
                      f"{type(error).__name__}: {error}", file=sys.stderr)
            compact.print_descriptions(*described)

            if pending:
                # With nothing in the commit to read cold, as when a compaction
                # only removed lines, the signing call prints no brief and
                # refuses.
                print("\nThe signing call can print its cold-read brief now, but signs only once each "
                      "of these is done:\n" if cold_items(assigned) else
                      "\nThe signing call will refuse until each of these is done:\n")
                for line in pending:
                    print(f"  {line}")
                print(f"\n  The steps are in {compact.STEPS}.")
            print()
            print_rules()
            token = issue_pass(goals, "check", _session(args), args.repo, rules)
            print_pass(token, [next_check(token, args.message_file, args.amend, args.repo)])
            print_commit_how(args.amend, args.message_file)
            return PASS_ISSUED
        if args.command == "compact":
            compact = compactor()
            try:
                if sum(map(bool, (args.verify, args.review, args.reviewed, args.abandon))) > 1:
                    raise Refused("--verify, --review, --reviewed and --abandon are separate "
                                  "steps; run one at a time")
                if args.compact_dispositions and not args.reviewed:
                    raise Refused("--dispositions goes with --reviewed, the reply it answers")
                if args.answers and not args.verify:
                    raise Refused("--answers goes with --verify, the step that reads it")
                given = compact.Given(tuple(args.referrers), args.paths_from, args.nul)
                # A closed stdin is None; only --paths-from - needs it.
                stdin = sys.stdin.buffer if sys.stdin is not None else None
                if args.nul and not args.paths_from:
                    raise Refused("-0 goes with --paths-from, the list it separates")
                if (args.review or args.reviewed or args.abandon) and given.supplied():
                    raise Refused("--review, --reviewed and --abandon read no other files; give "
                                  "the paths to --verify")
                if args.abandon:
                    return compact.abandon(args.file, user_state_dir(), pass_dir)
                if args.reviewed:
                    return compact.reviewed(args.file, user_state_dir(), pass_dir, args.reviewed,
                                            args.compact_dispositions)
                if args.verify:
                    return compact.verify(args.file, user_state_dir(), pass_dir, given, stdin,
                                          args.answers)
                if args.review:
                    return compact.review(args.file, user_state_dir(), _prose_command())
                return compact.brief(args.file, user_state_dir(), _prose_command(), given, stdin)
            except (ValueError, UnicodeDecodeError) as error:
                raise Refused(str(error))
        if args.command == "cost":
            # Refused, with git's reason, outside a repository: the cost
            # reads the index and the history.
            root = git(["rev-parse", "--show-toplevel"], args.repo).rstrip("\n")
            try:
                return compactor().cost_report(root)
            except ValueError as error:
                raise Refused(str(error))
        if args.command == "verify-staged":
            ok, reason = verify_staged(args.line, _read_stdin(), args.repo)
            print(reason)
            return 0 if ok else 1
        if args.command == "verify-commit":
            ok, reason = verify_commit(args.sha, args.repo)
            print(reason)
            return 0 if ok else 1
        if args.command == "sign":
            # stdout carries only the signed text, so a first call, which
            # signs nothing, prints to stderr and leaves stdout empty.
            goals = text_goals(args.goals, args.goals_file)
            if not args.token:
                if args.defer_cold_read:
                    raise Refused("--defer-cold-read goes with --pass, on the signing call")
                if args.edits:
                    raise Refused("--edits goes with --pass, on the signing call")
                require_goals(goals, "pass token")
                read_rules()
                print_goals(goals, sys.stderr)
                print_rules(sys.stderr)
                token = issue_pass(goals, "sign", _session(args))
                print_pass(token, [next_sign(token)], sys.stderr)
                return PASS_ISSUED
            if args.defer_cold_read and args.report:
                raise Refused("--defer-cold-read signs without a cold read, so it takes no "
                              "--cold-read")
            goals, _ = redeem_pass(args.token, goals, "sign")
            text = _read_stdin()
            # Signed first, so an empty text is refused before any brief.
            signed = sign(text, args.defer_cold_read)
            # The call with the report uses the comparison its brief was made
            # with, so it does not fetch the old body from GitHub.
            source = edited_body(args.edits) if args.edits and not args.report else ""
            if args.defer_cold_read:
                pass  # the posting hook accepts this footer only inside a round
            elif args.report:
                check_cold_read(args.token, pass_record(args.token), args.report,
                                args.dispositions, lambda _: split_footer(text)[0])
            elif cold := cold_post(text, goals, args.token, source):
                record_brief(args.token, cold, {"": split_footer(text)[0]})
                print_cold_read(args.token, cold,
                                next_sign(args.token, REPORT_FILE, DISPOSITIONS_FILE), sys.stderr)
                return COLD_READ_NEEDED
            spend_pass(args.token)
            print_goals(goals, sys.stderr)
            sys.stdout.write(signed)
            return 0
        if args.command == "verify-post":
            ok, reason = verify_post(_read_stdin())
            print(reason)
            return 0 if ok else 1
        if args.command == "hook-post":
            code, out, err = hook_post(_read_stdin(), args.host)
            sys.stdout.write(out)
            sys.stderr.write(err)
            return code
        if args.command == "hook-handback":
            code, out, err = hook_handback(_read_stdin(), args.host)
            sys.stdout.write(out)
            sys.stderr.write(err)
            return code
        if args.command == "hook-gate":
            # Its shell wrapper passes the message on only with exit 2, so
            # a crash here allows the call.
            code, message = hook_gate(_read_stdin())
            sys.stdout.write(message)
            return code
    except Refused as error:
        print(f"prose: {error}", file=sys.stderr)
        return 3 if args.command in ("verify-commit", "verify-staged") else 2
    except OSError as error:
        print(f"prose: {error}", file=sys.stderr)
        return 3 if args.command in ("verify-commit", "verify-staged") else 2
    return 2


def result_block():
    """The shared result-block script's path; refused when it is missing."""
    if not RESULT_BLOCK.is_file():
        raise Refused(
            f"the shared commit-trailer library is missing (expected {RESULT_BLOCK}); prose "
            f"must be installed as a symlink into a full shared-skills clone"
        )
    return RESULT_BLOCK


def render_result(trailer_lines):
    """The result block that ends a signing `prose check`, the only place the
    trailer is printed, as bytes. The shared script owns the block's format.
    It gets no --decisions: prose never has open decisions to report."""
    result = subprocess.run(
        ["sh", str(result_block()), "prose", "--"] + list(trailer_lines),
        capture_output=True, check=False,
    )
    if result.returncode != 0:
        raise Refused(result.stderr.decode("utf-8", errors=TEXT_ERRORS).strip()
                      or f"result-block.sh exited {result.returncode}")
    return result.stdout


def print_result(block):
    sys.stdout.flush()
    sys.stdout.buffer.write(block)
    sys.stdout.flush()


MESSAGE_GOALS = ("Reader goals for the commit message, most probable first. Order and cut "
                 "the message against them; each file below has goals of its own:")


def _goals_source(item, rule, message_from="--goals"):
    """(group key, heading, goals) for a listed item: which reader goals it
    gets, and the line that names where they came from. message_from names
    the option that gave the message's goals."""
    if item.path is None:
        return ("message",), f"The commit message, read with the goals above ({message_from}):", ()
    if item.deleted:
        return ("deleted",), "Deleted, so no reader; nothing to rewrite:", ()
    if rule is None:
        kind = "string" if item.note == STRING_NOTE else kind_of(item.path)
        label, who, goals = kind_default(kind)
        return (("default", kind),
                f"Reader goals by default, from the '{label}' row of rules.md's reader "
                f"table (read by {who}); --goals-for replaces them:", goals)
    if _specificity(rule, item.path)[0]:
        return ("exact", item.path), f"Reader goals for its exact path ({rule.where}):", rule.goals
    return (("pattern", rule),
            f"Reader goals from the pattern '{rule.pattern}' ({rule.where}):", rule.goals)


def print_check(assigned, flags=(), unused=(), message_from="--goals"):
    """The listing: each item under the reader goals it gets and where they
    came from, then the warnings. message_from names the option that gave
    the message's goals."""
    print(f"prose: {len(assigned)} piece(s) of prose in this commit. Do the pass over each "
          f"against the reader goals above it.")
    if any(item.path is not None and kind_of(item.path) != "comment" for item, _ in assigned):
        print("In a doc or spec, reread each changed passage inside its section, as that "
              "section's reader, before keeping it.")
    # One group per source of goals, in order of first use; each item goes
    # into the one group its own source names.
    groups = {}
    for item, rule in assigned:
        key, heading, goals = _goals_source(item, rule, message_from)
        groups.setdefault(key, (heading, goals, []))[2].append(item)
    for heading, goals, members in groups.values():
        print("\n" + heading + "\n")
        for number, goal in enumerate(goals, start=1):
            print(f"  {number}. {goal}")
        if goals:
            print()
        for item in members:
            print(f"  {item.what}" + (f"  ({item.note})" if item.note else ""))
    if unused:
        print("\nReader goals that match no listed file (a typo?):\n")
        for rule in unused:
            print(f"  '{rule.pattern}' ({rule.where})")
    if flags:
        print("\nFlags (warnings, not blocking):\n")
        for flag in flags:
            print(f"  {flag}")


def print_commit_how(amend, message_file):
    """How to commit with the trailer the signing call prints."""
    if amend:
        # The commit script makes a new commit; it cannot amend.
        print("Then amend with the Prose: line in the block it prints; never type it:\n")
        # The file the check read; stdin has none, so name what it must hold.
        named = ("<a file holding exactly the text checked>" if message_file == "-"
                 else shlex.quote(message_file))
        print(f'  git commit --amend -F {named} --trailer "<the Prose: line>"\n')
    else:
        print("Then commit through the commit script with the Prose: line in the block")
        print("it prints; never type it.\n")


if __name__ == "__main__":
    sys.exit(main())
