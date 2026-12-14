"""Tests for hooks: the picker hook and the post hook, called as Python and
through their shell scripts."""

import contextlib
import importlib
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import hooks
import post_hook
from common import verdicts_dir
from qtext import PERSON_REQUIRED_FORMAT, UNTAGGED_LINE, Question, question_hash, question_text, read_regions

HERE = Path(__file__).resolve().parent
TOKEN = "ghp_" + "a" * 36
SPEC_TRACE_LINE = PERSON_REQUIRED_FORMAT.format(skill="spec-trace")
# The start of a body listing one question under a question label.
OPEN = "Open questions:\n\n- "


def post_hash(text: str) -> str:
    return question_hash(question_text(Question("post", text)))


def picker_hash(text: str, labels: list[str]) -> str:
    return question_hash(question_text(Question("picker", text, tuple(labels))))


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp())
        os.chmod(self.dir, 0o700)
        self.state = self.dir / "state"
        patch = mock.patch.dict(os.environ, {"XDG_STATE_HOME": str(self.state)})
        patch.start()
        self.addCleanup(patch.stop)

    def tearDown(self) -> None:
        subprocess.run(["chmod", "-R", "u+rwx", str(self.dir)], check=True)
        subprocess.run(["rm", "-rf", str(self.dir)], check=True)

    def record(self, digest: str, verdict: str, age: float = 0, **extra: Any) -> None:
        """Write a verdict record as vet's second call writes one, with a
        default field for the verdict when none is given."""
        directory = verdicts_dir()
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{digest}.json"
        data: dict[str, Any] = {"version": 1, "hash": digest, "verdict": verdict,
                                "time": time.time() - age, **extra}
        if "category" not in extra and "field" not in extra:
            data["field"] = ({"recommended": "yes", "changes": "none"} if verdict == "ask"
                             else {"citation": "lore#1"} if verdict == "answered"
                             else {"where": "the report"})
        path.write_text(json.dumps(data), encoding="utf-8")
        os.chmod(path, 0o600)

    def write(self, name: str, text: str) -> str:
        (self.dir / name).write_text(text, encoding="utf-8")
        return name

    def call(self, run: Any, payload: Any) -> tuple[int, str]:
        raw = payload if isinstance(payload, str) else json.dumps(payload)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = run(raw)
        return code, err.getvalue()


# -- the picker hook -----------------------------------------------------------

def picker_payload(*questions: tuple[str, list[str]]) -> dict[str, Any]:
    return {"tool_name": "AskUserQuestion", "tool_input": {"questions": [
        {"question": q, "header": "h", "multiSelect": False,
         "options": [{"label": label, "description": "d"} for label in labels]}
        for q, labels in questions]}}


class Picker(Base):
    Q = "Should retries back off?"
    OPTIONS = ["Yes", "No"]

    def ask(self, *questions: tuple[str, list[str]]) -> tuple[int, str]:
        return self.call(hooks.run_ask, picker_payload(*questions))

    # @scenario inquisitor: An unvetted question is blocked
    def test_unvetted(self) -> None:
        code, err = self.ask((self.Q, self.OPTIONS))
        self.assertEqual(code, 2)
        self.assertIn("Should retries back off?", err)
        self.assertIn("Run the two calls on each question named", err)
        self.assertIn("vet --questions", err)

    def test_vetted_passes(self) -> None:
        self.record(picker_hash("Should retries  back\noff?", self.OPTIONS), "ask")
        self.assertEqual(self.ask(("Should retries back off?", self.OPTIONS))[0], 0)

    # @scenario inquisitor: Adding the related-decision line needs no second vetting
    # @scenario inquisitor: A trimmed related-decision line is left out of a picker question
    def test_related_line_added(self) -> None:
        self.record(picker_hash(self.Q, self.OPTIONS), "ask")
        code, _ = self.ask((self.Q + "\n  Related: https://github.com/o/r/pull/3 ", self.OPTIONS))
        self.assertEqual(code, 0)

    # @scenario inquisitor: A related-decision line holding a secret is blocked
    def test_related_line_with_a_secret(self) -> None:
        text = f"{self.Q}\nRelated: https://github.com/o/r/pull/3?t={TOKEN}"
        self.record(picker_hash(text, self.OPTIONS), "ask")
        code, err = self.ask((text, self.OPTIONS))
        self.assertEqual(code, 2)
        self.assertIn("credential", err)

    # @scenario inquisitor: A related-decision line holding a secret is blocked
    def test_secret_names_only_the_secret(self) -> None:
        text = f"{self.Q}\nRelated: https://github.com/o/r/pull/3?t={TOKEN}"
        code, err = self.ask((text, self.OPTIONS))
        self.assertEqual(code, 2)
        self.assertIn("credential", err)
        self.assertNotIn("no verdict", err)

    # Only the checks that need the records fail open; a credential blocks.
    # @scenario inquisitor: A related-decision line holding a secret is blocked
    def test_secret_blocked_when_records_unreadable(self) -> None:
        text = f"{self.Q}\nRelated: https://github.com/o/r/pull/3?t={TOKEN}"
        verdicts_dir().mkdir(parents=True)
        (verdicts_dir() / f"{picker_hash(text, self.OPTIONS)}.json").write_text("{bad")
        code, err = self.ask((text, self.OPTIONS))
        self.assertEqual(code, 2)
        self.assertIn("credential", err)
        self.assertNotIn("Run the two calls", err)
        with mock.patch("hooks.read_records", side_effect=RuntimeError("boom")):
            self.assertEqual(self.ask((text, self.OPTIONS))[0], 2)
        with mock.patch("hooks.read_records", return_value=None):
            code, err = self.ask((text, self.OPTIONS), ("Cap at a minute?", self.OPTIONS))
        self.assertEqual(code, 2)
        self.assertNotIn("question 2", err)

    # @scenario inquisitor: A question edited after vetting is blocked
    def test_edited(self) -> None:
        self.record(picker_hash(self.Q, self.OPTIONS), "ask")
        self.assertEqual(self.ask(("Should  retries\nback off?", self.OPTIONS))[0], 0)
        self.assertEqual(self.ask(("Should retries back off quickly?", self.OPTIONS))[0], 2)
        self.assertEqual(self.ask((self.Q, ["Yes", "Never"]))[0], 2)

    # The question's latest verdict is not ask.
    # @scenario inquisitor: A picker question whose latest verdict is not ask is blocked
    def test_stopped(self) -> None:
        digest = picker_hash(self.Q, self.OPTIONS)
        for verdict in ("answered", "deferred", "decided"):
            with self.subTest(verdict=verdict):
                self.record(digest, "ask", age=60)
                self.record(digest, verdict)
                code, err = self.ask((self.Q, self.OPTIONS))
                self.assertEqual(code, 2)
                self.assertIn(f"latest verdict is {verdict}", err)
        self.record(digest, "answered", field={"citation": "lore#7"})
        self.assertIn("citation: lore#7", self.ask((self.Q, self.OPTIONS))[1])
        self.record(digest, "deferred", field={"where": "docs/x.md"})
        self.assertIn("deferred (where: docs/x.md), so", self.ask((self.Q, self.OPTIONS))[1])
        # A record with a category holds no field, so the message names
        # the verdict alone.
        self.record(digest, "answered", category="personal")
        code, err = self.ask((self.Q, self.OPTIONS))
        self.assertEqual(code, 2)
        self.assertIn("latest verdict is answered, so", err)

    def test_stale(self) -> None:
        self.record(picker_hash(self.Q, self.OPTIONS), "ask", age=2 * 3600 + 5)
        self.assertEqual(self.ask((self.Q, self.OPTIONS))[0], 2)

    # @scenario inquisitor: The picker hook fails open
    def test_fails_open(self) -> None:
        self.assertEqual(self.call(hooks.run_ask, "not json")[0], 0)
        self.assertEqual(self.call(hooks.run_ask, {"tool_input": {"questions": "x"}})[0], 0)
        verdicts_dir().mkdir(parents=True)
        (verdicts_dir() / f"{picker_hash(self.Q, self.OPTIONS)}.json").write_text("{bad")
        self.assertEqual(self.ask((self.Q, self.OPTIONS))[0], 0)
        os.chmod(verdicts_dir(), 0)
        self.assertEqual(self.ask((self.Q, self.OPTIONS))[0], 0)
        with mock.patch("hooks.read_records", side_effect=RuntimeError("boom")):
            self.assertEqual(self.ask((self.Q, self.OPTIONS))[0], 0)

    # A question with a category passes when its record, which holds only
    # the hash, verdict, time and category, holds an ask.
    # @scenario inquisitor: The picker hook passes a question with a category whose record holds an ask
    def test_hash_only(self) -> None:
        self.record(picker_hash(self.Q, self.OPTIONS), "ask", category="personal")
        self.assertEqual(self.ask((self.Q, self.OPTIONS))[0], 0)

    def test_every_failed_question_is_named(self) -> None:
        self.record(picker_hash(self.Q, self.OPTIONS), "ask")
        code, err = self.ask((self.Q, self.OPTIONS), ("Cap at a minute?", self.OPTIONS))
        self.assertEqual(code, 2)
        self.assertIn("question 2", err)
        self.assertNotIn("question 1", err)


# -- the post hook -------------------------------------------------------------

class Post(Base):
    def bash(self, command: str) -> dict[str, Any]:
        return {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.dir)}

    def post(self, body: str, command: str = "gh issue comment 7 --body-file body.md"
             ) -> tuple[int, str]:
        self.write("body.md", body)
        return self.call(hooks.run_post, self.bash(command))

    def tool(self, tool: str, /, **tool_input: Any) -> tuple[int, str]:
        return self.call(hooks.run_post, {"tool_name": tool, "tool_input": tool_input,
                                          "cwd": str(self.dir)})

    # @scenario inquisitor: A post with an unvetted question is blocked
    def test_unvetted(self) -> None:
        body = f"We could retry.\n\n{OPEN}Should retries back off?\n"
        code, err = self.post(body, "gh pr create --title Retries --body-file body.md")
        self.assertEqual(code, 2)
        self.assertIn("the question 'Should retries back off?' has no verdict from the last 2 hours\n",
                      err)
        self.assertNotIn("vet", err)
        self.record(post_hash("Should retries back off?"), "ask")
        self.assertEqual(self.post(body, "gh pr create --title Retries --body-file body.md")[0], 0)

    # @scenario inquisitor: A question mark outside the regions is blocked
    def test_a_question_mark_outside_the_regions(self) -> None:
        self.record(post_hash("Should retries back off?"), "ask")
        for body, text in (("We could retry. Should we?\n", "We could retry. Should we?"),
                           ("> Should we?\n", "> Should we?"),
                           ("```\na ? b : c\n```\n", "a ? b : c")):
            with self.subTest(body=body):
                code, err = self.post(body + f"\n{OPEN}Should retries back off?\n")
                self.assertEqual(code, 2)
                self.assertIn(f"a `?` lies outside every region in {text!r}", err)
        body = f"{OPEN}Should retries back off?\n\nWhy not cache?\n\n```\na ? b\n```\n(not a question)\n"
        self.assertEqual(self.post(body)[0], 0)
        code, err = self.post(f"Rotate {TOKEN}?\n\n{OPEN}Should retries back off?\n")
        self.assertEqual(code, 2)
        self.assertIn("a `?` lies outside every region in a line holding a string shaped like a credential", err)
        self.assertNotIn(TOKEN, err)

    # @scenario inquisitor: A question mark in a URL needs no region
    def test_a_question_mark_in_a_url(self) -> None:
        for body in ("See https://x/?page=2 now.\n", "See [page 2](https://x/?page=2).\n"):
            with self.subTest(body=body):
                self.assertEqual(self.post(body), (0, ""))

    # The question's latest verdict is answered or decided.
    # @scenario inquisitor: A post question whose latest verdict is answered or decided is blocked
    def test_stopped(self) -> None:
        digest = post_hash("Should retries back off?")
        for verdict, field in (("answered", "lore#1"), ("decided", "the report")):
            with self.subTest(verdict=verdict):
                self.record(digest, "ask", age=60)
                self.record(digest, verdict)
                code, err = self.post(f"{OPEN}Should retries back off?\n")
                self.assertEqual(code, 2)
                self.assertIn(f"the question 'Should retries back off?' has the verdict {verdict}\n", err)
                self.assertNotIn(field, err)

    # @scenario inquisitor: A post is blocked when the verdict records cannot be read
    def test_records_unreadable(self) -> None:
        verdicts_dir().mkdir(parents=True)
        (verdicts_dir() / f"{post_hash('Should retries back off?')}.json").write_text("{bad")
        code, err = self.post(f"{OPEN}Should retries back off?\n")
        self.assertEqual(code, 2)
        self.assertIn("verdict records cannot be read", err)
        self.assertEqual(self.post("No question here.\n")[0], 0)

    # @scenario inquisitor: A post is blocked when the verdict records cannot be read
    def test_records_unlistable_and_no_question(self) -> None:
        verdicts_dir().mkdir(parents=True)
        os.chmod(verdicts_dir(), 0)
        self.assertEqual(self.post("No question here.\n")[0], 0)
        self.assertEqual(self.post(f"{OPEN}Should retries back off?\n")[0], 2)

    # The hook blocks a body that starts with a reserved prefix, such as
    # `User says: `, but lets a title starting with one through when it holds
    # no `?`.
    # @scenario inquisitor: A question in a title is refused on GitHub, Linear and Discord
    def test_title_with_a_reserved_prefix_passes(self) -> None:
        self.assertEqual(self.post("No question.\n", "gh pr create --title 'User says: retries' "
                                   "--body-file body.md")[0], 0)

    # The deferred question is listed under a question label, not a deferral
    # label such as "Not in this change:".
    # @scenario inquisitor: A question listed under the wrong label is blocked
    def test_deferred_under_a_question_label(self) -> None:
        self.record(post_hash("Should retries back off?"), "deferred")
        for command in ("gh issue comment 7 --body-file body.md",
                        "gh issue create --title Retries --body-file body.md"):
            for body in (f"{OPEN}Should retries back off?\n", f"{OPEN}Should retries back off?\n  @alice\n"):
                with self.subTest(command=command, body=body):
                    code, err = self.post(body, command)
                    self.assertEqual(code, 2)
                    self.assertIn("the question 'Should retries back off?', listed under a question "
                                  "label, has the verdict deferred\n", err)
                    self.assertNotIn("ask verdict", err)
                    self.assertNotIn("take out", err)

    # @scenario inquisitor: A deferred question may be listed in a post
    def test_deferred_listed(self) -> None:
        self.record(post_hash("Should retries back off?"), "deferred")
        self.assertEqual(self.post("Not in this change:\n\n- Should retries back off?\n")[0], 0)

    # @scenario inquisitor: A deferred question may be listed in a post
    def test_deferred_listed_with_the_untagged_line(self) -> None:
        self.record(post_hash("Should retries back off?"), "deferred")
        body = f"Not in this change:\n\n- Should retries back off?\n  {UNTAGGED_LINE}\n"
        self.assertEqual(self.post(body)[0], 0)

    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_mention_in_underscore_emphasis(self) -> None:
        self.record(post_hash("Should retries back off?\n_cc @alice_"), "deferred")
        self.assertEqual(self.post("Not in this change:\n\n- Should retries back off?\n"
                                   "  _cc @alice_\n")[0], 2)
        self.record(post_hash("Should retries back off?\n[option A](if @alice agrees)"), "deferred")
        self.assertEqual(self.post("Not in this change:\n\n- Should retries back off?\n"
                                   "  [option A](if @alice agrees)\n")[0], 2)

    def deferred_item(self, item: str, command: str = "gh issue comment 7 --body-file body.md"
                      ) -> int:
        """Post `item` as the only item under a deferral label, its found
        question recorded deferred; the hook's exit code."""
        body = f"Not in this change:\n\n- {item}\n"
        for found in read_regions(body).items:
            self.record(question_hash(question_text(found.question)), "deferred")
        if command.startswith("python3"):
            self.write("m.md", body)
            return self.call(hooks.run_post, self.bash(command))[0]
        return self.post(body, command)[0]

    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_mention_beside_backticks_that_open_no_span(self) -> None:
        self.assertEqual(self.deferred_item("Is \\` the separator @alice wants, or `|`?"), 2)
        self.assertEqual(self.deferred_item("Is ``` the fence @alice wants, or `~~~`?"), 2)

    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_mention_after_a_span_over_two_lines(self) -> None:
        self.assertEqual(self.deferred_item(
            "Should we rename `retry\n  policy` for @alice or keep `old`?"), 2)

    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_mention_after_a_fence_or_quote_in_the_item(self) -> None:
        for item in ("Should we X?\n  ```\n  code\n  ```\n  @bob what do you think",
                     "Should we X?\n  > quoted\n\n  @bob what do you think",
                     "Should we X?\n  ```\n  code\n  ```\n\n\tAsk @bob.",
                     "Should we X?\n  > quoted\n\n\tAsk @bob."):
            with self.subTest(item=item):
                self.assertEqual(self.deferred_item(item), 2)

    # A Discord role's mention notifies its members, as a team's does.
    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_discord_role_mention(self) -> None:
        command = "python3 /abs/discord_bot.py post --channel 1 --message-file m.md"
        self.assertEqual(self.deferred_item("Should we X? <@&789>", command), 2)

    # On Discord a mention counts on every line, even one an HTML comment fills.
    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_discord_mention_in_a_comment_line(self) -> None:
        command = "python3 /abs/discord_bot.py post --channel 1 --message-file m.md"
        self.assertEqual(self.deferred_item("Should we X?\n  <!-- <@123> -->", command), 2)

    # A mention after a blank line, indented less than the item's text,
    # is outside the item on GitHub, so the deferred item tags no one.
    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_mention_outside_the_items_text_column(self) -> None:
        self.assertEqual(self.deferred_item("Should we X?\n\n cc @bob"), 0)
        self.assertEqual(self.deferred_item("Should we X?\n\n  cc @bob"), 2)

    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_tag_or_mention_further_into_the_item(self) -> None:
        for item in ("Should we X?\n  ```\n  code\n  ```\n  @alice",
                     "Should we X?\n\n  ### Notes\n\n  Ask @alice."):
            with self.subTest(item=item):
                self.assertEqual(self.deferred_item(item), 2)

    # An MCP tool's body reaches the hook with its line endings, and a lone
    # carriage return ends a line, so the mention after it is in the item.
    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_mention_in_a_body_with_carriage_returns(self) -> None:
        body = ("Not in this change:\n\n- Should we X?\r  ask @alice now\n"
                "  Related: https://github.com/o/r/pull/3\n")
        for found in read_regions(body).items:
            self.record(question_hash(question_text(found.question)), "deferred")
        self.assertEqual(self.tool("mcp__github__add_issue_comment", owner="o", repo="r",
                                   issue_number=7, body=body)[0], 2)

    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_discord_mention_in_either_form(self) -> None:
        command = "python3 /abs/discord_bot.py post --channel 1 --message-file m.md"
        for mention in ("<@123456789>", "<@!123456789>"):
            with self.subTest(mention=mention):
                self.assertEqual(self.deferred_item(f"Should retries back off? {mention}",
                                                    command), 2)

    # Posted to Linear, a deferred item holding a profile link is blocked,
    # whether the link stands alone or is its `Related:` line. Posted
    # through gh (self.post), the same item passes.
    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    # @scenario answer-service: A Linear profile link in a post to Linear is a mention
    def test_deferred_linear_profile_link(self) -> None:
        for line in ("https://linear.app/acme/profiles/maya",
                     "Related: https://linear.app/acme/profiles/maya"):
            with self.subTest(line=line):
                body = f"Not in this change:\n\n- Should retries back off?\n  {line}\n"
                for found in read_regions(body).items:
                    self.record(question_hash(question_text(found.question)), "deferred")
                code, err = self.tool("mcp__linear__save_comment", issueId="X-1", body=body)
                self.assertEqual(code, 2)
                self.assertIn("has the verdict deferred, and a deferred item tags no one", err)
                self.assertEqual(self.post(body)[0], 0)

    # An `@alice` inside the URL of an item's `Related:` line tags alice:
    # the answer service counts that mention too.
    # @scenario inquisitor: A mention on a related-decision line tags
    def test_deferred_mention_on_a_related_line(self) -> None:
        self.assertEqual(self.deferred_item("Should retries back off?\n  Related: https://x/?u=@alice"), 2)

    # Naming a team tags its members.
    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_naming_a_team(self) -> None:
        self.assertEqual(self.deferred_item("Should @o/devs own the retry policy?"), 2)

    # On Discord a mention counts on quote lines and in code too. Through gh
    # the same items pass, since gh's reading skips quote lines and hidden code.
    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_discord_mention_in_a_quote_or_fence(self) -> None:
        command = "python3 /abs/discord_bot.py post --channel 1 --message-file m.md"
        for item in ("Should we X?\n  > <@1> decides",
                     "Should we X?\n  ````\n  ```\n  <@1>\n  ````",
                     "Should we X?\n  ```\n  <@1>\n  ```"):
            with self.subTest(item=item):
                self.assertEqual(self.deferred_item(item, command), 2)
                self.assertEqual(self.deferred_item(item), 0)

    # The hook counts a mention when in doubt: one in a code span, a link or
    # an inline HTML comment counts.
    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_mention_in_code_span_link_or_comment(self) -> None:
        for item in ("Should retries back off? <!-- @alice -->",
                     "Should `@alice` decide whether retries back off?",
                     "Should [@alice](https://x/) decide whether retries back off?"):
            with self.subTest(item=item):
                self.assertEqual(self.deferred_item(item), 2)

    # A mention on a `>` line, or in a code block or an HTML comment, does not count.
    # @scenario inquisitor: A deferred question may be listed in a post
    def test_deferred_mention_in_hidden_code_or_a_quote(self) -> None:
        for item in ("Should retries back off?\n\n  ```\n  @alice\n  ```",
                     "Should retries back off?\n  > @alice said so"):
            with self.subTest(item=item):
                self.assertEqual(self.deferred_item(item), 0)

    # A paragraph indented under the item, after a blank line, is the item's
    # text, not an indented code block, so its mention counts.
    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_mention_in_a_later_paragraph(self) -> None:
        self.assertEqual(self.deferred_item("Should retries back off?\n\n    Ask @alice."), 2)

    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_mentioning_a_person_in_its_text(self) -> None:
        question = "Should @alice decide whether retries back off?"
        self.record(post_hash(question), "deferred")
        code, err = self.post(f"Not in this change:\n\n- {question}\n")
        self.assertEqual(code, 2)
        self.assertIn("has the verdict deferred, and a deferred item tags no one", err)

    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_tagged(self) -> None:
        self.record(post_hash("Should retries back off?"), "deferred")
        code, err = self.post("Not in this change:\n\n- Should retries back off?\n  @alice\n")
        self.assertEqual(code, 2)
        self.assertIn("the question 'Should retries back off?' has the verdict deferred, and a "
                      "deferred item tags no one\n", err)
        # A mention on an ordinary line of the item, not a tag or `Related:`
        # line, tags too, and the refusal names no fix.
        self.record(post_hash("Should retries back off?\nAsk @alice first."), "deferred")
        code, err = self.post("Not in this change:\n\n- Should retries back off?\n"
                              "  Ask @alice first.\n")
        self.assertEqual(code, 2)
        self.assertIn("a deferred item tags no one", err)
        self.assertNotIn("vet", err)

    # An MCP tool's body can hold a lone carriage return, which a gh body
    # file read as text cannot. It ends a line, so the tag line after it is
    # in the item.
    # @scenario inquisitor: A deferred question that tags a person, team or role is blocked
    def test_deferred_tag_line_after_a_carriage_return(self) -> None:
        body = "Not in this change:\n\n- Should we X?\r  @alice\n"
        for found in read_regions(body).items:
            self.record(question_hash(question_text(found.question)), "deferred")
        code, err = self.tool("mcp__linear__save_comment", issueId="X-1", body=body)
        self.assertEqual(code, 2)
        self.assertIn("a deferred item tags no one", err)

    # In a body whose lines end in lone carriage returns, the hook numbers
    # lines as the mention reading does. Misnumbered, the @bob line would
    # fall inside the item and block it; numbered right, the untagged
    # deferred item passes.
    # @scenario inquisitor: A deferred question may be listed in a post
    def test_deferred_listed_in_a_body_of_carriage_returns(self) -> None:
        body = "Not in this change:\r\r- Should we X?\r\rOther text @bob\r"
        for found in read_regions(body).items:
            self.record(question_hash(question_text(found.question)), "deferred")
        self.assertEqual(self.tool("mcp__linear__save_comment", issueId="X-1", body=body)[0], 0)

    # @scenario inquisitor: A post with a stale verdict is blocked
    def test_stale(self) -> None:
        digest = post_hash("Should retries back off?")
        self.record(digest, "ask", age=2 * 3600 + 5)
        code, err = self.post(f"{OPEN}Should retries back off?\n")
        self.assertEqual(code, 2)
        self.assertIn("Should retries back off?", err)
        self.record(digest, "deferred", age=2 * 3600 + 5)
        self.assertEqual(self.post("Not in this change:\n\n- Should retries back off?\n")[0], 2)

    # @scenario inquisitor: A question listed under the wrong label is blocked
    def test_ask_listed_as_deferred(self) -> None:
        self.record(post_hash("Should retries back off?"), "ask")
        code, err = self.post("Not done:\n\n- Should retries back off?\n")
        self.assertEqual(code, 2)
        self.assertIn("the question 'Should retries back off?', listed under a deferral label, has "
                      "the verdict ask\n", err)
        self.assertNotIn("Open questions", err)
        self.assertEqual(self.post("Open questions:\n\n- Should retries back off?\n")[0], 0)

    # @scenario inquisitor: A call that sends no post passes the post hook
    def test_no_post(self) -> None:
        self.assertEqual(self.call(hooks.run_post, self.bash("gh pr view 7"))[0], 0)
        self.assertEqual(self.tool("mcp__linear__get_issue", id="X-1")[0], 0)
        self.assertEqual(self.call(hooks.run_post, {"tool_name": "Read",
                                                    "tool_input": {"file_path": "x"}})[0], 0)

    # A JSON value other than an object passes too.
    # @scenario inquisitor: A hook payload that is not JSON passes the post hook
    def test_not_json(self) -> None:
        self.assertEqual(self.call(hooks.run_post, "not json")[0], 0)
        self.assertEqual(self.call(hooks.run_post, "[1]")[0], 0)

    # post_hook decides whether the call posts before it imports the hooks
    # module, so a failing import of that module blocks only a call that posts.
    # @scenario inquisitor: A failure blocks a call only once the hook knows it posts
    def test_a_crash_after_deciding_blocks_only_a_post(self) -> None:
        with mock.patch.dict(sys.modules, {"hooks": None}):
            self.assertEqual(self.call(post_hook.run, self.bash("gh pr view 7"))[0], 0)
            code, err = self.call(post_hook.run, self.bash(
                "gh issue comment 1 --body 'Should we X?'"))
        self.assertEqual(code, 2)
        self.assertIn("the hook failed (ModuleNotFoundError", err)

    # A SystemExit after deciding blocks too, since the call posts.
    def test_a_system_exit_after_deciding_blocks(self) -> None:
        with mock.patch.object(hooks, "posts_problems", side_effect=SystemExit(1)):
            code, _ = self.call(post_hook.run, self.bash(
                "gh issue comment 1 --body 'Should we X?'"))
        self.assertEqual(code, 2)

    # post_hook imports hooks only after deciding, never when it loads.
    def test_post_hook_loads_without_hooks(self) -> None:
        saved = sys.modules.pop("post_hook")
        try:
            with mock.patch.dict(sys.modules, {"hooks": None}):
                fresh = importlib.import_module("post_hook")
                self.assertEqual(self.call(fresh.run, self.bash("gh pr view 7"))[0], 0)
        finally:
            sys.modules["post_hook"] = saved

    def test_a_payload_that_is_no_json_object_posts_nothing(self) -> None:
        for raw in ("not json", "[1]"):
            with self.subTest(raw=raw):
                self.assertIsInstance(post_hook.decide(raw), post_hook.post_reader.NoPost)

    # A crash while deciding leaves nothing showing the call posts, so the call
    # goes through with a warning.
    # @scenario inquisitor: A failure blocks a call only once the hook knows it posts
    def test_a_crash_while_deciding_lets_the_call_through(self) -> None:
        out = io.StringIO()
        with mock.patch.object(post_hook.post_reader, "read_posts", side_effect=RuntimeError("x")), \
                contextlib.redirect_stdout(out):
            code, err = self.call(post_hook.run, self.bash(
                "gh issue comment 1 --body 'Should we X?'"))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out.getvalue()), {"systemMessage": (
            "inquisitor: the post hook could not tell whether this call posts (RuntimeError), "
            "so it was not checked.")})

    # @scenario inquisitor: A GitHub MCP post is checked
    def test_github_mcp(self) -> None:
        for name in ("mcp__github__add_issue_comment", "mcp__claude_ai_GitHub__add_issue_comment"):
            with self.subTest(name=name):
                code, err = self.tool(name, owner="o", repo="r", issue_number=7,
                                      body=f"{OPEN}Should retries back off?")
                self.assertEqual(code, 2)
                self.assertIn("Should retries back off?", err)

    # @scenario inquisitor: A post whose body cannot be read is blocked
    def test_unreadable(self) -> None:
        code, err = self.call(hooks.run_post,
                              self.bash('gh pr comment 5 --body "$(cat body.md)"'))
        self.assertEqual(code, 2)
        self.assertIn("gh pr comment <number> --body-file <file>", err)

    # @scenario inquisitor: A tool-call post with a reserved prefix is blocked
    def test_reserved_prefix(self) -> None:
        code, err = self.call(hooks.run_post,
                              self.bash("gh issue comment 7 --body 'User says: yes'"))
        self.assertEqual(code, 2)
        self.assertIn("User says:", err)
        review = {"body": "Looks fine.", "event": "COMMENT",
                  "comments": [{"path": "a.py", "line": 1, "body": "User says: yes"}]}
        self.write("review.json", json.dumps(review))
        self.assertEqual(self.call(hooks.run_post, self.bash(
            "gh api repos/o/r/pulls/5/reviews -X POST --input review.json"))[0], 2)
        self.assertEqual(self.call(hooks.run_post,
                                   self.bash("gh issue comment 7 --body 'Says: yes'"))[0], 0)

    # @scenario inquisitor: A reserved prefix in markup is blocked too
    def test_reserved_prefix_in_markup(self) -> None:
        for body in ("'**User says:** yes'", "' User says: yes'"):
            with self.subTest(body=body):
                self.assertEqual(self.call(hooks.run_post, self.bash(
                    f"gh issue comment 7 --body {body}"))[0], 2)

    # @scenario inquisitor: A question in a title is refused on GitHub, Linear and Discord
    def test_title(self) -> None:
        self.record(post_hash("Retry with backoff?"), "ask")
        self.record(post_hash("Retries?"), "ask")
        self.record(post_hash("Ship it?"), "ask")
        code, err = self.post("No question.\n", "gh pr create --title 'Retry with backoff?' "
                              "--body-file body.md")
        self.assertEqual(code, 2)
        self.assertIn("ask it in the post's body", err)
        code, err = self.tool("mcp__linear__save_project", name="Retries?")
        self.assertEqual(code, 2)
        self.assertIn("ask it in a comment on an issue", err)
        self.assertNotIn("description", err)
        code, err = self.call(hooks.run_post, self.bash(
            "python3 /abs/discord_bot.py thread --message-id 9 --name 'Ship it?'"))
        self.assertEqual(code, 2)
        self.assertIn("ask it in the post's body", err)
        self.assertEqual(self.post("No question.\n", "gh pr create --title 'Retry with backoff' "
                                   "--body-file body.md")[0], 0)

    # @scenario inquisitor: A question in a Linear project's summary is refused
    def test_linear_summary(self) -> None:
        self.record(post_hash("Should retries back off?"), "ask")
        for summary in ("Should retries back off?", f"{OPEN}Should retries back off?",
                        "Backoff:\n\n```\nretry?\n```\n"):
            with self.subTest(summary=summary):
                code, err = self.tool("mcp__linear__save_project", id="p", summary=summary)
                self.assertEqual(code, 2)
                self.assertIn("ask it in a comment on an issue", err)
                self.assertNotIn("description", err)
        self.assertEqual(self.tool("mcp__linear__save_project", id="p",
                                   summary="Backoff:\n\n```\nretry?\n```\n(not a question)\n")[0], 0)
        self.assertEqual(self.tool("mcp__linear__save_project", id="p",
                                   summary="User says: go")[0], 2)

    # @scenario inquisitor: A Discord message through discord-bot is vetted
    def test_discord(self) -> None:
        command = "python3 /abs/discord_bot.py post --message-file m.md"
        self.write("m.md", f"{OPEN}Should retries back off?")
        code, err = self.call(hooks.run_post, self.bash(command))
        self.assertEqual(code, 2)
        self.assertIn("Should retries back off?", err)
        self.write("m.md", "User says: yes")
        self.assertEqual(self.call(hooks.run_post, self.bash(command))[0], 2)

    # @scenario inquisitor: A question in a Linear issue's description is refused
    def test_linear_description(self) -> None:
        self.record(post_hash("Should retries back off?"), "ask")
        self.record(post_hash("Should we cache?"), "deferred")
        for text, said in (("Should retries back off?", "ask it in a comment on an issue"),
                           (f"{OPEN}Should retries back off?", "ask it in a comment on an issue"),
                           (f"{OPEN}Back off, or retry at once.", "ask it in a comment on an issue"),
                           (f"{OPEN}Cap retries\n(not a question)\n", "ask it in a comment on an issue"),
                           ("Not in this change:\n\n- Should we cache?\n",
                            "list it in a comment on an issue, under a deferral label"),
                           ("Not in this change:\n\n- Whether to cache\n",
                            "list it in a comment on an issue, under a deferral label")):
            with self.subTest(text=text):
                code, err = self.tool("mcp__linear__save_issue", id="X-1", description=text)
                self.assertEqual(code, 2)
                self.assertIn(said, err)
                if text.startswith("Not in"):
                    self.assertNotIn("ask", err)
        code, err = self.tool("mcp__linear__save_issue", id="X-1", description=(
            f"Why?\n\n{OPEN}Back off\n  why?\n- Cap retries\n\nNot in this change:\n\n- Caching\n"))
        self.assertEqual(code, 2)
        self.assertEqual([len([x for x in err.splitlines() if t in x]) for t in ("'Why?'", "Back off", "Cap", "Caching")],
                         [1, 1, 1, 1])
        secret = "ghp_" + "a" * 36
        for text in (f"Use {secret}", f"Use key`{secret}`?", f"Use key**{secret}**", f"Use key[{secret}](u)?",
                     f"Use key\n  `{secret}`"):
            with self.subTest(text=text):
                code, err = self.tool("mcp__linear__save_issue", id="X-1", description=f"{OPEN}{text}\n")
                self.assertEqual(code, 2)
                self.assertNotIn(secret, err)
        for text in ("See https://example.com/a?b=1\n",
                     "Backoff:\n\n```\nretry?\n```\n(not a question)\n"):
            with self.subTest(text=text):
                self.assertEqual(self.tool("mcp__linear__save_issue", id="X-1", description=text)[0], 0)
        self.assertEqual(self.tool("mcp__linear__save_issue", id="X-1", description="User says: go")[0], 2)

    # @scenario inquisitor: A Linear comment through the Linear MCP is vetted
    def test_linear(self) -> None:
        self.assertEqual(self.tool("mcp__linear__save_comment", issueId="X-1",
                                   body="User says: yes")[0], 2)
        question = "Should this repository adopt spec-trace?"
        self.record(post_hash(question), "ask", requires="spec-trace")
        code, err = self.tool("mcp__linear__save_comment", issueId="X-1", body=OPEN + question)
        self.assertEqual(code, 2)
        self.assertIn("person-required line", err)
        self.assertEqual(self.tool("mcp__linear__save_comment", issueId="X-1",
                                   body=f"{OPEN}{question}\n  {SPEC_TRACE_LINE}")[0], 0)
        self.write("m.md", OPEN + question)
        self.assertEqual(self.call(hooks.run_post, self.bash(
            "python3 /abs/discord_bot.py post --message-file m.md"))[0], 2)

    # @scenario inquisitor: A missing or misplaced person-required line is blocked
    # @scenario inquisitor: A question spec-trace requires is posted with its line
    def test_person_required(self) -> None:
        question = "Should this repository adopt spec-trace?"
        self.record(post_hash(question), "ask", requires="spec-trace")
        self.assertEqual(self.post(f"{OPEN}{question}\n  {SPEC_TRACE_LINE}\n")[0], 0)
        for body in (f"{OPEN}{question}\n",
                     f"{OPEN}{question}\n  {PERSON_REQUIRED_FORMAT.format(skill='prose')}\n"):
            with self.subTest(body=body):
                code, err = self.post(body)
                self.assertEqual(code, 2)
                self.assertIn(question, err)
        other = "Should retries back off?"
        self.record(post_hash(other), "ask")
        code, err = self.post(f"{OPEN}{other}\n  {SPEC_TRACE_LINE}\n")
        self.assertEqual(code, 2)
        self.assertIn(other, err)

    # @scenario inquisitor: A tag made for an App's post blocks a plain gh post
    def test_app_identity(self) -> None:
        question = "Should retries back off?"
        self.record(post_hash(question), "ask", identity="bot")
        body = f"{OPEN}{question}\n  @alice\n"
        code, err = self.post(body, "gh pr comment 5 --body-file body.md")
        self.assertEqual(code, 2)
        self.assertIn("--identity bot", err)
        self.assertEqual(self.post(body, "python3 /abs/github_app.py --identity bot gh pr comment 5 "
                                   "--body-file body.md")[0], 0)

    # @scenario inquisitor: A post holding a question with a category is blocked
    def test_category(self) -> None:
        self.record(post_hash("Can the path traversal be exploited?"), "ask",
                    category="vulnerability")
        code, err = self.post(f"{OPEN}Can the path traversal be exploited?\n")
        self.assertEqual(code, 2)
        self.assertIn("security advisory", err)

    # @scenario inquisitor: A token added to a link target after vetting is blocked
    def test_token_in_link_target(self) -> None:
        self.record(post_hash("Should we use [the docs](https://x/)?"), "ask")
        self.assertEqual(self.post(f"{OPEN}Should we use [the docs](https://x/)?\n")[0], 0)
        code, err = self.post(f"{OPEN}Should we use [the docs](https://x/?token={TOKEN})?\n")
        self.assertEqual(code, 2)
        self.assertIn("credential", err)

    # @scenario inquisitor: A Related or tag line after a line ending no question is scanned
    def test_related_after_no_question(self) -> None:
        for line in (f"Related: https://x/?t={TOKEN}", f"@alice {TOKEN}",
                     f"https://linear.app/acme/profiles/{TOKEN}"):
            with self.subTest(line=line):
                self.assertEqual(self.post(f"We retry.\n{line}\n")[0], 2)

    # @scenario inquisitor: Adding the tag line keeps the vetted hash
    def test_tag_line_added(self) -> None:
        self.record(post_hash("Should retries back off?"), "ask")
        for tag in ("@alice", UNTAGGED_LINE):
            with self.subTest(tag=tag):
                body = ("Open questions:\n\n- Should retries back off?\n"
                        f"  Related: https://github.com/o/r/pull/3\n  {tag}\n")
                self.assertEqual(self.post(body)[0], 0)

    # @scenario inquisitor: Each person a requiring skill names gets a tag line
    # (spec-trace's checker fails CI on a tag naming no scenario.) The post hook passes a
    # question reach requires with a tag line for each named person, below its
    # person-required line, without vetting it again.
    def test_tag_lines_for_each_named_person(self) -> None:
        question = "May we try a referral program?"
        self.record(post_hash(question), "ask", requires="reach")
        required = PERSON_REQUIRED_FORMAT.format(skill="reach")
        self.assertEqual(self.post(f"{OPEN}{question}\n  {required}\n  @alice\n  @zed\n")[0], 0)

    # @scenario inquisitor: Signing after vetting keeps the post vetted
    def test_signed(self) -> None:
        self.record(post_hash("Should retries back off?"), "ask")
        self.assertEqual(self.post(f"{OPEN}Should retries back off?\n\nprose ✓ 3f2a91\n")[0], 0)


# -- the scripts and hook.json ---------------------------------------------------

class Scripts(Base):
    def script(self, name: str, payload: str, env: dict[str, str] | None = None
               ) -> subprocess.CompletedProcess[str]:
        return subprocess.run([str(HERE / name)], input=payload, capture_output=True, text=True,
                              env={**os.environ, "XDG_STATE_HOME": str(self.state), **(env or {})},
                              check=False)

    # Both hooks are on by default, and neither writes, deletes or uses up a
    # verdict record, so one ask passes more than one call.
    # @scenario inquisitor: The hooks run once installed, and a verdict passes more than one call
    def test_on_and_spend_no_record(self) -> None:
        manifest = json.loads((HERE.parent / "hook.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["default"], "enabled")
        commands = {h["command"]: h["events"]["claude"] for h in manifest["hooks"]}
        self.assertEqual(commands["scripts/check-ask.sh"],
                         {"event": "PreToolUse", "matcher": "^AskUserQuestion$"})
        self.assertEqual(commands["scripts/check-post.sh"]["event"], "PreToolUse")
        self.record(picker_hash("Should retries back off?", ["Yes", "No"]), "ask")
        self.record(post_hash("Should we cap at a minute?"), "ask")
        (self.dir / "c.md").write_text(f"{OPEN}Should we cap at a minute?\n", encoding="utf-8")
        picker = json.dumps(picker_payload(("Should retries back off?", ["Yes", "No"])))
        post = json.dumps({"tool_name": "Bash", "cwd": str(self.dir), "tool_input": {
            "command": "gh pr comment 5 --body-file c.md"}})
        for _ in range(2):
            self.assertEqual(self.script("check-ask.sh", picker).returncode, 0)
            self.assertEqual(self.script("check-post.sh", post).returncode, 0)
        self.assertEqual(len(list(verdicts_dir().iterdir())), 2)

    # @scenario inquisitor: The picker hook fails open
    def test_ask_script_fails_open(self) -> None:
        broken = {"PATH": str(self.dir)}
        (self.dir / "python3").write_text("#!/bin/sh\nexit 1\n")
        os.chmod(self.dir / "python3", 0o755)
        self.assertEqual(self.script("check-ask.sh", "{}", broken).returncode, 0)
        result = self.script("check-ask.sh", json.dumps(picker_payload(("Retry?", ["Yes"]))))
        self.assertEqual(result.returncode, 2)

    # @scenario inquisitor: The picker hook fails open
    def test_ask_script_without_its_folder(self) -> None:
        # dirname fails. This python3 exits 2 as a real one does when
        # inquisitor.py is not in the folder, so the script must not run it.
        bin_dir = Path(tempfile.mkdtemp(dir=self.dir))
        for name, status in (("dirname", 1), ("python3", 2)):
            (bin_dir / name).write_text(f"#!/bin/sh\nexit {status}\n")
            os.chmod(bin_dir / name, 0o755)
        for shell in ("/bin/sh", "/bin/dash"):
            if not os.path.exists(shell):
                continue
            with self.subTest(shell=shell):
                result = subprocess.run([shell, str(HERE / "check-ask.sh")], input="{}", cwd=self.dir,
                                        capture_output=True, text=True, check=False,
                                        env={**os.environ, "PATH": str(bin_dir)})
                self.assertEqual((result.returncode, result.stderr), (0, ""))

    # @scenario inquisitor: A verdict recorded in another repository counts
    def test_another_repository(self) -> None:
        self.record(picker_hash("Should retries back off?", ["Yes", "No"]), "ask")
        other = self.dir / "other-clone"
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        result = subprocess.run(
            [str(HERE / "check-ask.sh")], cwd=other, capture_output=True, text=True, check=False,
            input=json.dumps(picker_payload(("Should retries back off?", ["Yes", "No"]))),
            env={**os.environ, "XDG_STATE_HOME": str(self.state)})
        self.assertEqual(result.returncode, 0, result.stderr)

    def fake_python(self, version_ok: bool, status: int) -> str:
        """A PATH whose python3 passes the `-c` version check or not, and
        exits with status when run on anything else."""
        bin_dir = Path(tempfile.mkdtemp(dir=self.dir))
        (bin_dir / "python3").write_text(
            f"#!/bin/sh\n[ \"$1\" = -c ] && exit {0 if version_ok else 1}\nexit {status}\n")
        os.chmod(bin_dir / "python3", 0o755)
        return f"{bin_dir}:/usr/bin:/bin"

    # Python stopping before it can tell whether the call posts lets the
    # call through with a warning. Only exit 3 blocks; Python's own exit 2
    # does not.
    def test_post_script_lets_a_python_crash_through(self) -> None:
        result = self.script("check-post.sh", self.GH_POST, {"PATH": self.fake_python(True, 1)})
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {"systemMessage": (
            "inquisitor: the post hook stopped (exit 1) before it could tell whether this call "
            "posts, so it was not checked.")})
        # Python exits 2 itself when it cannot open its script, so only 3
        # blocks.
        result = self.script("check-post.sh", self.GH_POST, {"PATH": self.fake_python(True, 2)})
        self.assertEqual(result.returncode, 0)
        self.assertIn("stopped (exit 2)", result.stdout)
        self.assertEqual(self.script("check-post.sh", self.GH_POST,
                                     {"PATH": self.fake_python(True, 3)}).returncode, 2)
        self.assertEqual(self.script("check-post.sh", "not json").returncode, 0)

    def test_post_script_without_post_hook_py(self) -> None:
        lone = Path(tempfile.mkdtemp(dir=self.dir)) / "check-post.sh"
        lone.write_text((HERE / "check-post.sh").read_text())
        os.chmod(lone, 0o755)
        result = subprocess.run([str(lone)], input=self.GH_POST, capture_output=True, text=True,
                                check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("stopped (exit 2)", result.stdout)

    def test_post_script_compares_the_version(self) -> None:
        for version, warned in (("(3, 10, 14, 'final', 0)", True),
                                ("(3, 11, 0, 'final', 0)", False)):
            with self.subTest(version=version):
                bin_dir = Path(tempfile.mkdtemp(dir=self.dir))
                (bin_dir / "python3").write_text(
                    f"#!/bin/sh\nif [ \"$1\" = -c ]; then exec {shlex.quote(sys.executable)} -c "
                    f"\"import sys; sys.version_info = {version}; $2\"; fi\nexit 0\n")
                os.chmod(bin_dir / "python3", 0o755)
                result = self.script("check-post.sh", self.GH_POST,
                                     {"PATH": f"{bin_dir}:/usr/bin:/bin"})
                self.assertEqual(result.returncode, 0)
                self.assertEqual(self.NEEDS_PYTHON in result.stdout, warned)

    def test_post_script_without_its_folder(self) -> None:
        # dirname is missing, so the folder lookup fails after the version
        # check passes.
        bin_dir = Path(tempfile.mkdtemp(dir=self.dir))
        (bin_dir / "python3").write_text("#!/bin/sh\nexit 0\n")
        os.chmod(bin_dir / "python3", 0o755)
        result = self.script("check-post.sh", self.GH_POST, {"PATH": str(bin_dir)})
        self.assertEqual(result.returncode, 0)
        self.assertIn("cannot find its folder", result.stdout)
        self.assertEqual(result.stderr, "")

    # Python runs isolated, so a module on PYTHONPATH cannot stand in for one
    # the hook imports.
    def test_post_script_ignores_pythonpath(self) -> None:
        planted = Path(tempfile.mkdtemp(dir=self.dir))
        (planted / "json.py").write_text("import sys\nsys.exit(0)\n")
        result = self.script("check-post.sh", self.GH_POST, {"PYTHONPATH": str(planted)})
        self.assertEqual(result.returncode, 2, result.stdout)

    GH_POST = json.dumps({"tool_name": "Bash", "tool_input": {
        "command": "gh issue comment 1 --body 'Should we X?'"}})
    NEEDS_PYTHON = ("inquisitor: python3 3.11 or newer is missing, so this post was not "
                    "checked; the inquisitor needs python3 3.11 or newer: install it.")

    # @scenario inquisitor: Without python3 3.11 the post hook warns and lets the call through
    # (3.11 or newer; here there is no python3 at all).
    def test_post_script_without_python3(self) -> None:
        # The PATH has neither python3 nor dirname. Finding the script's own
        # folder needs dirname, so a warning about python3 shows the python3
        # check runs first.
        bin_dir = self.dir / "bin"
        bin_dir.mkdir()
        result = self.script("check-post.sh", self.GH_POST, {"PATH": str(bin_dir)})
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {"systemMessage": self.NEEDS_PYTHON})

    # A python3 older than 3.11, such as macOS's stock 3.9, counts as missing.
    # @scenario inquisitor: Without python3 3.11 the post hook warns and lets the call through
    def test_post_script_with_an_old_python3(self) -> None:
        result = self.script("check-post.sh", self.GH_POST, {"PATH": self.fake_python(False, 0)})
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), {"systemMessage": self.NEEDS_PYTHON})

    # @scenario inquisitor: A GitHub MCP post is checked
    def test_matchers(self) -> None:
        manifest = json.loads((HERE.parent / "hook.json").read_text(encoding="utf-8"))
        matcher = next(h["events"]["claude"]["matcher"] for h in manifest["hooks"]
                       if h["command"] == "scripts/check-post.sh")
        for name in ("Bash", "mcp__github__create_issue", "mcp__plugin_x_github__create_issue",
                     "mcp__claude_ai_GitHub__create_issue", "mcp__linear__save_project",
                     "mcp__plugin_x_linear__save_comment", "mcp__claude_ai_Linear__save_issue"):
            self.assertIsNotNone(re.fullmatch(matcher, name), name)
        self.assertIsNone(re.fullmatch(matcher, "Read"))


if __name__ == "__main__":
    unittest.main()
