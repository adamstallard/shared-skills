#!/usr/bin/env python3
"""Tests for post_reader.py. Prose's posting hook and the inquisitor's post
hook both call post_reader.py to learn what a shell command or tool call
would post. Each test checks one scenario of the gh-post spec
(openspec/specs/gh-post/spec.md).

    python3 test_post_reader.py
"""

# The tests reach into the module they check.
# pyright: reportPrivateUsage=false

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import post_reader  # noqa: E402
from post_reader import NoPost, Post, Unreadable  # noqa: E402


class Reader(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        for name in ("c.md", "body.md", "b.md", "tmpl.md"):
            (self.dir / name).write_text(f"text of {name}\n")
        (self.dir / "m.md").write_text("User says: yes")
        (self.dir / "c.json").write_text(json.dumps({"body": "Done."}))
        (self.dir / "r.json").write_text(json.dumps(
            {"body": "ok", "comments": [{"path": "a.py", "body": "Why?"}]}))

    def read(self, command: str) -> post_reader.Result:
        return post_reader.read_command(command, str(self.dir))

    def posts(self, command: str) -> list[Post]:
        found = self.read(command)
        self.assertIsInstance(found, list, f"{command!r} gave {found!r}")
        assert isinstance(found, list)
        return found

    def bodies(self, command: str) -> list[str]:
        return [post.body for post in self.posts(command) if not post.title]

    def titles(self, command: str) -> list[str]:
        return [post.body for post in self.posts(command) if post.title]

    def assert_no_post(self, *commands: str) -> None:
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(self.read(command), NoPost())

    def assert_unreadable(self, *commands: str) -> None:
        for command in commands:
            with self.subTest(command=command):
                found = self.read(command)
                self.assertIsInstance(found, Unreadable)
                assert isinstance(found, Unreadable)
                self.assertIn(post_reader.CANONICAL_FORMS, found.why)

    def payload(self, tool: str, tool_input: object) -> post_reader.Result:
        return post_reader.read_posts({"tool_name": tool, "tool_input": tool_input}, "claude")


class ReadPosts(Reader):
    # @scenario gh-post: Both post hooks read a post through the shared reader
    def test_a_hook_payload_s_post_is_read_from_its_file(self):
        payload = {"tool_name": "Bash", "cwd": str(self.dir),
                   "tool_input": {"command": "gh pr comment 5 --body-file c.md"}}
        self.assertEqual(post_reader.read_posts(payload, "claude"),
                         [Post("gh pr comment --body-file c.md", "text of c.md\n")])
        cursor = {"command": "gh pr comment 5 --body-file c.md", "cwd": str(self.dir)}
        self.assertEqual(post_reader.read_posts(cursor, "cursor"),
                         [Post("gh pr comment --body-file c.md", "text of c.md\n")])

    # @scenario gh-post: An MCP comment field is read
    def test_mcp_body_and_comment_keys_are_read_at_any_depth(self):
        for tool in ("mcp__github__add_issue_comment", "mcp__plugin_gh_github__review"):
            with self.subTest(tool=tool):
                self.assertEqual(self.payload(tool, {"comment": "ok"}), [Post("comment", "ok")])
        self.assertEqual(
            self.payload("mcp__github__create_review",
                         {"comments": [{"path": "a", "body": "nested"}]}),
            [Post("comments[0].body", "nested")])
        cursor = {"tool_name": "add_issue_comment", "mcp_server_name": "github",
                  "tool_input": json.dumps({"body": "x"})}
        self.assertEqual(post_reader.read_posts(cursor, "cursor"), [Post("body", "x")])
        self.assertEqual(self.payload("mcp__github__add_issue_comment", {"body": " "}),
                         NoPost())


class Linear(Reader):
    # @scenario gh-post: A Linear MCP comment and description are read
    def test_a_comment_and_a_description(self):
        for tool in ("mcp__linear__save_comment", "mcp__plugin_x_linear__save_comment"):
            with self.subTest(tool=tool):
                self.assertEqual(self.payload(tool, {"issueId": "A-1", "body": "User says: yes"}),
                                 [Post("body", "User says: yes", "linear")])
        self.assertEqual(
            self.payload("mcp__linear__save_issue",
                         {"title": "Retries?", "description": "Should retries back off?"}),
            [Post("description", "Should retries back off?", "linear", summary_text=True),
             Post("title", "Retries?", "linear", title=True)])
        unread: list[dict[str, object]] = [
            {"id": "A-1", "patch": [{"op": "append", "text": "x"}]},
            {"id": "A-1", "patch": [], "description": "x"},
            {"team": "T", "template": "Bug"},
            {"team": "T", "template": "Bug", "description": ""}]
        for given in unread:
            with self.subTest(given=given):
                self.assertIsInstance(self.payload("mcp__linear__save_issue", given),
                                      Unreadable)
        self.assertEqual(
            self.payload("mcp__linear__save_issue",
                         {"team": "T", "template": "Bug", "description": "mine"}),
            [Post("description", "mine", "linear", summary_text=True)])
        cursor = {"tool_name": "save_comment", "mcp_server_name": "linear",
                  "tool_input": json.dumps({"body": "x"})}
        self.assertEqual(post_reader.read_posts(cursor, "cursor"),
                         [Post("body", "x", "linear")])

    # @scenario gh-post: A Linear MCP call with no text is no post
    def test_a_call_with_no_text(self):
        self.assertEqual(self.payload("mcp__linear__save_issue", {"id": "A-1", "state": "Done"}),
                         NoPost())
        self.assertEqual(self.payload("mcp__linear__get_issue", {"id": "A-1"}), NoPost())


class PostVerbs(Reader):
    # @scenario gh-post: The gh post verbs are a closed list
    def test_the_post_verbs_and_whole_words(self):
        for noun, verbs in (("pr", post_reader.PR_VERBS), ("issue", post_reader.ISSUE_VERBS)):
            for verb in verbs:
                with self.subTest(noun=noun, verb=verb):
                    # Each is a post verb given a word that may hold text.
                    self.assert_unreadable(f"gh {noun} {verb} 5 $X")
        self.assert_unreadable("gh api -X POST repos/o/r/x -f a=b $X",
                               "python3 /abs/discord_bot.py post --message-file m.md $X")
        # Words that only resemble a post: a longer word, a verb gh issue
        # lacks, a read, or text after a comment.
        self.assert_no_post("gh pr view 5 --comments $X", "gh issue review 5 $X",
                            "gh pr view 5 $X # comment-x", "gh prx comment $X",
                            "gh repo view o/api $X", "gh api repos/o/r/pulls/5 $X",
                            "python3 /abs/discord_bot.py read $X",
                            "echo /abs/discord_bot.py posted $X")

    # @scenario gh-post: A gh command off the list passes unread
    def test_gh_commands_off_the_list_send_no_post(self):
        self.assert_no_post(
            "gh release create v1.2 --notes 'Ready?'",
            "gh project item-create 1 --owner o --body 'Should retries back off?'",
            "gh agent-task create 'Should retries back off?'",
            "gh c 5 -b 'Should retries back off?'")

    # @scenario gh-post: A gh api read piped into a script is no post
    def test_a_gh_api_read_piped_into_python_is_no_post(self):
        script = "python3 -c 'import json, sys; print(json.load(sys.stdin)[\"title\"])'"
        self.assert_no_post(f"gh api repos/o/r/pulls/5 | {script}",
                            f"python3 /abs/github_app.py gh api repos/o/r/pulls/5 | {script}")

    # @scenario gh-post: A script's argument ending in /gh starts no gh command
    def test_only_a_gh_after_the_script_starts_a_gh_command(self):
        self.assert_no_post('python3 /x/prose.py check --goals-for cmd/gh "$GOALS" -F msg.txt',
                            "python3 -I /x/tool.py --identity b x gh pr comment 5 --body x",
                            '"$T" check --goals-for cmd/gh "$GOALS" -F msg.txt')
        self.assert_unreadable("/abs/prose.py sign --goals g; gh pr create --body x",
                               "python3 -I /abs/github_app.py --identity b gh pr comment 5 --body x",
                               "python3 -I /abs/github_app.py --identity=b run -- gh pr comment 5 --body x",
                               "/abs/github_app.py --identity b gh pr comment 5 --body x",
                               '"$PY" /abs/github_app.py gh pr comment 5 --body x',
                               "python3 -I /x/tool.py --identity b /opt/bin/gh pr comment 5 --body x",
                               "python3 -m github_app gh pr comment 5 --body x")
        # python's -m with no module, or github-app's run with no command after
        # it and its optional --, runs nothing.
        self.assert_no_post("python3 /abs/github_app.py run; gh pr view 5",
                            "python3 /abs/github_app.py run --; gh pr view 5",
                            "python3 -m; gh pr view 5", '"$PY" -I -m; gh pr view 5')


class Canonical(Reader):
    # @scenario gh-post: A post chained to another command is unreadable and the block names the forms
    def test_a_chained_post_is_unreadable(self):
        self.assert_unreadable("cd /x && gh pr comment 5 --body-file c.md",
                               "gh pr comment 5 --body-file c.md > out.txt")
        found = self.read("cd /x && gh pr comment 5 --body-file c.md")
        assert isinstance(found, Unreadable)
        self.assertIn("gh pr comment <number> --body-file <file>", found.why)

    # @scenario gh-post: A command the reader can't read exactly is unreadable
    def test_a_command_it_cannot_read(self):
        self.assert_unreadable("gh pr comment 5 --body `cat c.md`", "gh pr comment 5 --body $'x'",
                               'gh pr comment 5 --body "a$X"', "gh pr comment 5 $FLAGS",
                               'gh $N comment 5 --body "see issue, then edit"')

    # @scenario gh-post: Only a word the shell leaves alone is literal
    def test_literal_words(self):
        for word in ("'a $b'", '"a b"', "hi"):
            with self.subTest(word=word):
                self.assertTrue(post_reader.literal(word))
        for word in ('"$X"', "hi*", "~/notes", "'open", "=x", "''=x"):
            with self.subTest(word=word):
                self.assertFalse(post_reader.literal(word))

    # @scenario gh-post: A canonical gh post is read
    def test_canonical_gh_posts(self):
        self.assertEqual(self.read("gh pr create --title t --body-file body.md --base main"),
                         [Post("gh pr create --body-file body.md", "text of body.md\n"),
                          Post("gh pr create --title", "t", title=True)])
        self.assertEqual(self.bodies("gh issue comment 5 --body '$(not run)'"), ["$(not run)"])
        self.assertEqual(self.read("gh issue comment 5 --body 'Done.'"),
                         [Post("gh issue comment --body", "Done.")])
        self.assertEqual(self.read("gh issue close 5 --comment 'done'"),
                         [Post("gh issue close --comment", "done")])
        for command in (
                "gh pr create --title t --body x --repo o/r --base main --head f --draft "
                "--label a --assignee @me --reviewer b --milestone v1",
                "gh pr edit 5 --body x --title t", "gh issue edit 5 --body x",
                "gh pr review 5 --comment --body x", "gh pr review 5 --approve --body x",
                "gh pr review 5 --request-changes --body x", "gh pr reopen 5 --comment x",
                "gh issue reopen 5 --comment x", "gh pr close 5 --comment x"):
            with self.subTest(command=command):
                self.assertEqual(self.bodies(command), ["x"])

    # @scenario gh-post: A gh post in any other form is unreadable
    def test_other_gh_forms(self):
        self.assert_unreadable(
            "gh pr comment 5 -b hi", "gh pr comment 5 --body=hi", "gh pr comment 5 -F c.md",
            'gh pr comment 5 --body "$(cat c.md)"', "cat c.md | gh pr comment 5 --body-file -",
            "gh pr comment 5 --body-file -", "gh pr comment 5 --body-file missing.md",
            "gh pr comment 5 --body-file .",
            "gh pr create --title t --template tmpl.md", "gh pr create --fill",
            "gh pr revert 5 --body x", "gh pr comment 5 --body a --body b",
            "gh pr comment 5 --body a --body-file c.md", "gh pr comment --body x",
            "gh pr comment x5 --body x", "gh issue close 5 --body x",
            "gh pr review 5 --body x", "gh pr review 5 --comment",
            "gh pr review 5 --approve --comment --body x",
            "gh pr comment 5 --body x --edit-last", "gh -R o/r pr comment 5 --body x",
            "gh pr -R o/r comment 5 --body x", "gh pr comment 5 --body", "gh pr new --body x",
            "gh pr comment 5 --body hi*", "gh pr create --title t --body x --draft=true",
            "gh issue close 5 -c done", "gh pr create -t x -T tmpl.md")
        # A merge commit's message is no post.
        self.assert_no_post("gh pr merge 5 --body 'will comment'")


class Splitting(Reader):
    # @scenario gh-post: A command line splits into simple commands
    def test_operators_reserved_words_and_whole_words(self):
        self.assert_no_post(
            "gh pr view 1 | grep x || true && echo y; ls & wc -l; gh pr edit 1 --add-label x",
            "gh pr view 1 |& head -1; gh pr edit 1 --add-label x\ngh pr ready 1",
            "if gh pr view 3; then gh pr ready 3; else gh issue edit 3 --add-label x; fi",
            "while false; do echo 'gh pr create'; done; { gh pr edit 1 --add-label x; }",
            "! time grep -q 'gh pr create' a.md",
            "make gh-pages && gh issue edit 3 --add-label deployed")
        self.assert_unreadable("if true; then gh pr comment 1 --body x; fi",
                               "gh pr view 1 | gh pr comment 1 --body-file -")

    # @scenario gh-post: A subshell's and an unquoted substitution's commands are read
    def test_subshells_and_substitutions(self):
        self.assert_no_post("(cd sub && gh pr edit 3 --add-assignee @me)",
                            "echo $(gh pr edit 5 --add-assignee @me)")
        self.assert_unreadable("(cd sub && gh pr comment 3 --body hi)",
                               "echo $(gh pr comment 5 --body yo)",
                               "(gh pr comment 3 --body hi)")

    # @scenario gh-post: A backslash-newline and a comment are read as nothing
    def test_a_continuation_and_a_comment(self):
        found = self.read("gh pr comment 5 \\\n--body-file b.md # reply")
        self.assertEqual(found, [Post("gh pr comment --body-file b.md", "text of b.md\n")])

    # @scenario gh-post: A form the reader can't split exactly is unreadable
    def test_forms_it_cannot_split(self):
        post = "gh pr edit 1 --add-label x"
        self.assert_unreadable(
            f"echo `date`; {post}", f"cat <(echo); {post}", f"echo $'a'; {post}",
            f"echo ${{x:-y}}; {post}", f'echo "$(date)"; {post}', f"echo 'open; {post}",
            f"(cat <<'EOF'\nx\nEOF\n); {post}", f"cat <<EOF\n$(date)\nEOF\n{post}",
            f"{post} 12>/dev/null", f"{post} # it's", f"{post} # a; b")

    # The shell runs a `$(…)` in a heredoc's text only when the heredoc's
    # delimiter holds no quote or backslash.
    # @scenario gh-post: A form the reader can't split exactly is unreadable
    def test_a_substitution_in_a_heredoc(self):
        text = "u=$(gh pr comment 5 --body hi)\nEOF"
        self.assert_no_post(*[f"cat > n.py <<{quoted}\n{text}" for quoted in (
            "'EOF'", '"EOF"', "\\EOF")])
        self.assert_unreadable(f"cat > n.py <<EOF\n{text}")


class NoPostLines(Reader):
    # @scenario gh-post: A command that sends no body is no post
    def test_commands_that_send_no_body(self):
        self.assert_no_post(
            "gh pr edit 5 --add-label spec",
            "gh pr edit 5 --add-assignee x --add-reviewer y --milestone m",
            "gh pr edit 5 --add-assignee @me --add-reviewer bob --milestone v1",
            "gh pr ready", "gh issue close 5", "gh pr list", "gh pr review 5 --approve",
            "gh pr view 5 -c", "python3 /abs/github_app.py gh pr edit 5 --add-label spec")
        self.assert_no_post("cd x && gh api -X DELETE repos/o/r/issues/comments/9")
        self.assert_unreadable("cd x && gh api -X POST repos/o/r/releases --input c.json",
                               "gh pr edit 5 --add-label $L --body x")

    # @scenario gh-post: Text that only names a post is no post
    def test_data_commands(self):
        # A command other than gh, python or a skill's script only holds the
        # text.
        self.assert_no_post("echo 'run gh pr create next'",
                            *[f"{name} 'gh pr create'" for name in (
                                "echo", "cat", "grep", "rg", "git", "jq", "make", "wc")])

    # A word only ending in gh, pr or a verb is not that word.
    # @scenario gh-post: The gh post verbs are a closed list
    def test_a_word_ending_in_a_post_word(self):
        self.assert_no_post("xgh pr create -b hi", "echo gh pr xcreate",
                            "echo gh xpr create")

    # A command run through another command is not read, so it sends no post.
    # @scenario gh-post: A command run through another command passes unread
    def test_gh_as_an_argument(self):
        self.assert_no_post("echo gh pr create", "xargs gh pr comment 5 -b x",
                            "sudo gh pr comment 5 -b x", "bash -c 'gh pr comment 5 --body x'",
                            "echo 'gh pr comment 5 -b x' | sh", "time gh pr comment 5 --body x")

    # Code handed to python3, git or sh is not read either, so it sends no post.
    # @scenario gh-post: A command run through another command passes unread
    def test_code_given_to_a_data_command(self):
        self.assert_no_post("python3 -c 'import os; os.system(\"gh pr comment 5 -b x\")'",
                            "git -c 'alias.p=!gh pr comment 5 -b x' p",
                            "echo 'gh pr comment 5 -b x' | python3")


class Input(Reader):
    def test_input_into_a_group(self):
        self.assert_unreadable("echo x | { cat; gh pr comment 5 --body-file -; }",
                               "cat b.md | while read l; do gh pr comment 5 --body \"$l\"; done")
        # Input into a group that holds no command that clearly posts sends
        # no post.
        self.assert_no_post("echo 'gh pr comment 5 -b x' | { cat; wc -l; }",
                            "echo 'gh pr comment 5 -b x' | { cat; gh pr view 5; }",
                            "echo 'gh pr comment 5 -b x' | (cat; gh pr view 5)",
                            "echo 'gh pr comment 5 -b x' | cat $(gh pr view 5)",
                            "echo 'gh pr comment 5 -b x' | while read l; do gh pr view; done",
                            "echo x | { cat; gh release view v1; }")

    # @scenario gh-post: A command that sends no body is no post
    def test_input_into_one_gh_command(self):
        self.assert_no_post("cat c.md | gh pr view 5 && gh pr edit 5 --add-label spec",
                            "cat c.md | gh pr edit 5 --add-label spec")
        self.assert_unreadable("cat c.md | gh pr edit 5 --body-file -")

    # Piped input into a gh command that sends a body is unreadable; into a
    # gh command that only reads, it sends no post.
    def test_input_into_another_gh_command(self):
        self.assert_unreadable("cat c.md | gh pr comment 5 --body-file -",
                               "gh issue create --title t --body-file - < c.md")
        # gh release is not a surface the reader covers.
        self.assert_no_post("cat q.json | gh api repos/o/r/pulls/5",
                            "cat q.json | gh pr view 5",
                            "cat notes.md | gh release create v1 --notes-file -",
                            "gh release create v1 --notes-file - < notes.md")


class GithubApp(Reader):
    # @scenario gh-post: A post sent through the github-app skill is read
    def test_the_script_s_forms(self):
        for command in (
                "python3 /abs/github_app.py gh pr create --title t --body-file body.md",
                'G="$HOME/github_app.py"; python3 "$G" --identity bot gh pr comment 5 '
                "--body-file body.md",
                "python3 $D/github_app.py --identity=bot run -- gh pr comment 5 "
                "--body-file body.md"):
            with self.subTest(command=command):
                self.assertEqual(self.bodies(command), ["text of body.md\n"])
                self.assertEqual(self.titles(command), ["t"] if "--title" in command else [])
        # prose reads a create's flags, such as --dry-run, from the gh call
        # github-app's script runs.
        self.assertEqual(post_reader.gh_command(
            "G=/s/github_app.py; python3 $G gh pr create --dry-run -b x"),
            ["pr", "create", "--dry-run", "-b", "x"])
        self.assertIsNone(post_reader.gh_command("cd x && gh pr create -b x"))

    # @scenario gh-post: A github-app post is told from a plain gh post
    def test_via_github_app(self):
        app = self.read("python3 /abs/github_app.py --identity bot gh pr comment 5 "
                        "--body-file c.md")
        plain = self.read("gh pr comment 5 --body-file c.md")
        assert isinstance(app, list) and isinstance(plain, list)
        self.assertEqual([p.via_github_app for p in app], [True])
        self.assertEqual([p.via_github_app for p in plain], [False])
        api = self.read("python3 /abs/github_app.py gh api repos/o/r/issues/5/comments "
                        "-X POST --input c.json")
        assert isinstance(api, list)
        self.assertEqual([p.via_github_app for p in api], [True])

    # @scenario gh-post: Another script given gh's arguments is unreadable
    def test_another_script(self):
        self.assert_unreadable("python3 /tmp/other.py gh pr comment 5 --body-file c.md")

    # @scenario gh-post: The github-app script after another command is unreadable where a direct gh call is
    def test_the_script_after_another_command(self):
        self.assert_unreadable(
            "cd x && python3 /abs/github_app.py gh pr comment 5 --body-file c.md",
            "cd x && gh pr comment 5 --body-file c.md")

    # @scenario gh-post: The github-app script through an unassigned variable is unreadable
    def test_an_unassigned_variable(self):
        for command in ('python3 "$G" gh pr comment 5 --body-file c.md',
                        'G=/abs/github_app.py; unset G; python3 "$G" gh pr comment 5 '
                        "--body-file c.md",
                        "G=/abs/github_app.py; G=/tmp/x.py; python3 $G gh pr comment 5 "
                        "--body-file c.md"):
            with self.subTest(command=command):
                found = self.read(command)
                self.assertIsInstance(found, Unreadable)
                assert isinstance(found, Unreadable)
                self.assertIn("Assign the variable in the same command", found.why)
                self.assertIn("write the script's path", found.why)

    # @scenario gh-post: A gh read through an unset G is no post
    def test_a_read_through_an_unset_variable(self):
        self.assert_no_post('python3 "$G" gh pr view 12 --comments',
                            'python3 "$G" gh api repos/o/r/pulls/5')
        self.assert_unreadable('python3 "$G" gh api -X POST repos/o/r/issues/5/comments '
                               "-f body=hi")

    # @scenario gh-post: A gh api call through the github-app script is judged as a direct one
    def test_gh_api_through_the_script(self):
        self.assertEqual(self.bodies(
            "python3 /abs/github_app.py gh api repos/o/r/issues/5/comments -X POST "
            "--input c.json"), ["Done."])
        self.assert_unreadable("python3 /abs/github_app.py --identity bot gh api -X PATCH "
                               "repos/o/r/issues/comments/9 -f body=x")


class GithubAppApi(Reader):
    """github-app's api command, read as gh api (gh-post spec,
    openspec/specs/gh-post/spec.md; the rules came from the gh-post delta in
    openspec/changes/archive/2026-12-10-github-app-relay-token)."""

    def setUp(self):
        super().setUp()
        (self.dir / "c.json").write_text(json.dumps({"body": "User says: yes"}))

    # @scenario gh-post: A canonical post through the api command is read
    def test_a_canonical_post_through_the_api_command_is_read(self):
        found = self.posts("python3 /abs/github_app.py --identity maya-relay api "
                           "repos/o/r/issues/5/comments -X POST --input c.json")
        self.assertEqual([(p.body, p.via_github_app, p.title) for p in found], [("User says: yes", True, False)])

    # @scenario gh-post: A read through the api command is no post
    def test_a_read_through_the_api_command_is_no_post(self):
        self.assert_no_post('G=/abs/github_app.py; python3 "$G" api repos/o/r/pulls/5',
                            "python3 /abs/github_app.py api repos/o/r/pulls/5 | python3 -c 'import sys'")

    # @scenario gh-post: An api write in any other form is unreadable
    # (any form but the canonical one: the whole line is python or python3, the
    # script, any --identity options, then `api <endpoint> -X <method> --input <file>`)
    def test_an_api_write_in_any_other_form_is_unreadable(self):
        self.assert_unreadable(
            "python3 /abs/github_app.py api repos/o/r/issues/5/comments -f body='User says: yes'",
            "cd x && python3 /abs/github_app.py api repos/o/r/issues/5/comments -X POST --input c.json")
        # The same lines with gh api are unreadable too.
        self.assert_unreadable(
            "gh api repos/o/r/issues/5/comments -f body='User says: yes'",
            "cd x && gh api repos/o/r/issues/5/comments -X POST --input c.json")

    # @scenario gh-post: Four commands each hold an api word
    def test_four_commands_each_hold_an_api_word(self):
        lines = ['python3 /abs/github_app.py --identity=a --identity b api repos/o/r/pulls/5',
                 "python3 -m github_app api repos/o/r/pulls/5",
                 "python3 -mpkg.github_app.__main__ api repos/o/r/pulls/5",
                 'python3.12 -u "$G" api repos/o/r/pulls/5']
        for line in lines:
            with self.subTest(line=line):
                # Each is read as gh api: as written it is a read and no post, and
                # with a field write it is unreadable.
                self.assert_no_post(line)
                self.assert_unreadable(line + " -X POST -f body=x")
        # python's -X takes a value, so "$G" is the script; -c runs code, so the
        # word after it is no script.
        write = "api repos/o/r/issues/5/comments -f body=x"
        self.assert_unreadable(f'python3 -X dev "$G" {write}')
        self.assert_no_post(f'python3 -c "$CODE" {write}', f'python3 -m "$M" {write}', f"python3 -mpkg.$X {write}", f"python3 /abs/other.py {write}",
                            f"python3 /abs/github_app.py --x {write}", f'python3 -c "$CODE" github_app.py {write}')

    # @scenario gh-post: Four commands each hold an api word
    def test_an_api_call_is_checked_in_each_plain_form(self):
        write = "--identity b api repos/o/r/issues/5/comments -f body=x"
        for run in ("/abs/github_app.py", "python /abs/github_app.py", "/usr/bin/python3.12 -I -W error /abs/github_app.py",
                    "python3 -m github_app", "python3 -I -mgithub_app", '"$PY" /abs/github_app.py',
                    '"$PY" -u /abs/github_app.py', '"$PY" -m github_app', '"$D/github_app.py"', 'python3 "$D/github_app.py"',
                    "GH_REPO=o/r python3 /abs/github_app.py", "if X=1 /abs/github_app.py",
                    "python3 /abs/github_app.py run -- python3 /abs/github_app.py"):
            with self.subTest(run=run):
                self.assert_unreadable(f"{run} {write}")

    # @scenario gh-post: An api call outside the github-app skill's form is unreadable
    # The skill's form is python or python3, then the script by its path or by
    # a variable the line assigns it, then any --identity options, then api.
    # Each line below holds an api word and posts with -X POST, and each is
    # outside that form (an option before the script, no python, -m), so none
    # is read.
    def test_an_api_call_outside_the_skills_form_is_unreadable(self):
        self.assert_unreadable(
            'G=/abs/github_app.py; python3 -u "$G" api repos/o/r/issues/5/comments -X POST --input c.json',
            "/abs/github_app.py --identity maya-relay api repos/o/r/issues/5/comments -X POST --input c.json",
            "python3 -m github_app --identity=a --identity=maya-relay api repos/o/r/issues/5/comments "
            "-X POST --input c.json")

    # @scenario gh-post: A github-app api call run by a variable clearly posts
    def test_an_api_call_run_by_a_variable(self):
        write = "--identity b api repos/o/r/issues/5/comments -X POST --input c.json"
        self.assert_unreadable(f'G=/abs/github_app.py; "$G" {write}', f'"$G" {write}',
                               f'cd x && G=/abs/github_app.py && "$G" {write}',
                               '"$G" --identity=b api repos/o/r/issues/5/comments -f body=x')
        self.assert_no_post('G=/abs/github_app.py; "$G" --identity b api repos/o/r/pulls/5',
                            '"$G" --identity b api repos/o/r/pulls/5',
                            'echo "$G" --identity b api repos/o/r/issues/5/comments -f body=x')

    # @scenario gh-post: A github-app api call run by a variable clearly posts
    def test_an_api_call_run_by_a_python_variable(self):
        write = "api repos/o/r/issues/5/comments -X POST --input c.json"
        self.assert_unreadable(f'PY=python3; G=/abs/github_app.py; "$PY" "$G" {write}',
                               f'PY=python3; G=/abs/github_app.py; "$PY" "$G" --identity b {write}')
        # Reads, with options such as -t that mean a post's text elsewhere in gh.
        self.assert_no_post('PY=python3; G=/abs/github_app.py; "$PY" "$G" api repos/o/r/pulls/5',
                            '"$PY" "$D/github_app.py" api repos/o/r/pulls -X GET -f state=open',
                            '"$PY" "$G" --identity b api repos/o/r/pulls -X GET -f state=open',
                            '"$PY" "$G" run -- python3 /abs/github_app.py api repos/o/r/pulls -X GET -f state=open',
                            '"$G" --identity="$B" api repos/o/r/pulls --jq .x -t y')

    # @scenario gh-post: A command run by a variable with no sign of github-app holds no api word
    def test_another_program_run_by_a_variable(self):
        self.assert_no_post('"$JIRA" issue create --title "Fix the api"', '"$TEA" pr comment 5 --body "the api"',
                            '"$ROOT/dev.sh" api -f compose.yml', '"$HOME/bin/glab" api projects/1/issues -f title=x',
                            'G=/x/glab; "$G" api p -f a=b', 'X=$Y; ~/bin/glab api p -f a=b',
                            'echo $(date) "$D" api -f x=1')
        self.assert_no_post('"$ROOT/dev.sh" --identity b api -f compose.yml',
                            'echo $X; codesign --identity me a; "$DEV" api -f compose.yml',
                            'K=$H/k; age -d --identity "$K" s.age; "$TEA" pr comment 5 --body "the api"',
                            'gh auth status; "$NODE" "$ROOT/cli.js" api --input x',
                            'gh auth status; "$PY" -R "$R" api projects/1/issues -f title=x')

    def test_a_command_that_ends_before_its_subcommand(self):
        self.assert_no_post('"$G"; echo api', "python3 /abs/github_app.py | gh pr list",
                            '"$G" --identity b; echo api')

    # @scenario gh-post: A github-app api call run through another command passes unread
    def test_an_api_call_run_through_another_command(self):
        call = "python3 /abs/github_app.py api repos/o/r/issues/5/comments -f body=x"
        self.assert_no_post(f"env {call}", f"xargs {call}", f"echo {call}", f"timeout 9 {call}", f"time {call}",
                            f"bash -c '{call}'", "xargs /abs/github_app.py api repos/o/r/issues/5/comments -f body=x",
                            "python3 x.py github_app.py api repos/o/r/issues/5/comments -f body=x")

    # @scenario gh-post: Four commands each hold an api word
    def test_a_module_joined_to_its_option(self):
        self.assert_unreadable("python3 -mgithub_app api repos/o/r/issues/5/comments -f body=x")

    # @scenario gh-post: The gh post verbs are a closed list
    # @scenario gh-post: A line the reader can't split is judged by what it mentions
    # The word sequences that mention a post include github-app's api command
    # (gh-post spec: *A command mentions a gh post verb by a skill's
    # sequence*). _api_word_text, the text check for a line the reader cannot
    # split, finds those words. A line the reader can split is judged exactly
    # instead, so a read, or a commit message that only names the words, is no
    # post; a line it cannot split that holds them, then a field or --input,
    # is unreadable.
    def test_an_api_word_mentions_a_post_verb_unless_its_call_is_a_read(self):
        self.assertTrue(post_reader._api_word_text("python3 /abs/github_app.py api x"))
        self.assertFalse(post_reader._api_word_text("echo the api is down; python3 x.py"))
        self.assert_no_post("git commit -m 'github_app api'", "python3 -m github_app api repos/o/r/pulls/5")
        # A line the splitter cannot read is matched coarsely, as a gh api line is.
        self.assertIsNone(post_reader._split("python3 /abs/github_app.py api repos/o/r/pulls/`x` -f body=x"))
        self.assert_unreadable("python3 /abs/github_app.py api repos/o/r/pulls/`x` -f body=x")
        self.assert_unreadable("echo `date`; python3 /abs/github_app.py api repos/o/r/issues/5/comments "
                               "-X POST --input c.json")
        self.assert_unreadable('echo `date`; python3 "$G" api repos/o/r/issues/5/comments -X POST --input c.json')


class ClearlyPosts(Reader):
    """A command that clearly posts, but whose body the reader cannot
    take, is reported Unreadable, which makes the post hook block it. Each
    test uses the commands its own tagged scenario names."""

    def assert_unread(self, *commands: str) -> None:
        for command in commands:
            with self.subTest(command=command):
                self.assertIsInstance(self.read(command), Unreadable)

    # @scenario gh-post: A post after assignments or keywords clearly posts
    # A gh post after an earlier command, an environment assignment or a
    # shell keyword such as `if`.
    def test_a_post_after_assignments_or_keywords(self):
        self.assert_unread("cd x && GH_REPO=o/r gh pr comment 5 --body x",
                           "if FOO=1 gh pr comment 5 --body x; then :; fi")

    # @scenario gh-post: A post verb that may send text clearly posts
    # A variable may expand into a body, unless it stands for the verb's one
    # target or an option's value. A variable in place of the command group,
    # or a GH_TOKEN assignment, also leaves the command unread.
    def test_a_post_verb_that_may_send_text(self):
        self.assert_unread("gh pr comment 5 $X", 'gh pr create "$@"',
                           "gh pr edit 5 --add-label $L --body x", "gh $N comment 5 --body x",
                           "GH_TOKEN=x gh pr comment 5 --body x")
        self.assert_no_post("gh pr close $N", "gh pr edit $N --add-label x",
                            "gh pr edit 5 --add-label $L", "gh pr close 5 --milestone $X")
        # These options take no value, so a variable after one is a further
        # argument that may hold text; after an option that takes a value,
        # such as `--milestone $X` above, the variable is that value. The
        # reader does not check the options per verb, so `close` tries all.
        for option in ("--draft", "-d", "--remove-milestone", "--fill", "--fill-first",
                       "--fill-verbose", "--web", "-w", "--no-maintainer-edit", "--dry-run",
                       "--approve", "--request-changes", "--edit-last", "--delete-last",
                       "--yes"):
            self.assert_unread(f"gh pr close 5 {option} $X")

    # @scenario gh-post: A gh api call that sends text clearly posts
    # Any field sent with -f or -F counts as text, a graphql query included.
    def test_a_gh_api_call_that_sends_text(self):
        self.assert_unread('gh api graphql -f query="$Q"', "gh api graphql -F query=@q.graphql",
                           "cd x && gh api repos/o/r/issues/5/comments -f body=hi")
        self.assert_no_post("gh api -X DELETE repos/o/r/issues/comments/9",
                            "gh api repos/o/r/git/refs/heads/x -X DELETE")

    # @scenario gh-post: A line the reader can't split is judged by what it mentions
    # When the post reader cannot split a line into commands, the line is
    # unreadable if its text holds a word sequence from the spec's closed
    # list of gh post verbs, `gh api` with a field among them. `gh pr view`
    # is not on it, nor is `gh pr merge`, whose --body is a commit message.
    def test_a_line_it_cannot_split(self):
        self.assert_unread(
            "git commit -m \"$(cat <<'EOF'\nTeach the reader about gh pr comment\nEOF\n)\"",
            "echo `date`; gh api repos/o/r/issues/5/comments -f body=hi")
        self.assert_no_post("git commit -F msg.txt", "echo `date`; gh pr view 5",
                            'gh pr merge 5 --body "$(cat c)"')

    # @scenario gh-post: A plain GET in a line the reader can't split sends no post
    # So does a call whose field, `-f "$F"`, does not show that it sends text.
    def test_a_get_in_a_line_it_cannot_split(self):
        self.assert_no_post(
            'for n in 1 2; do t="$(gh api "repos/o/r/issues/$n" --jq .title)"; echo "$t"; done',
            'while read -r n; do gh api "repos/o/r/issues/$n"; done < <(seq 3)',
            "n=`cat n`; gh api repos/o/r/issues/$n | cut -d: -f1",
            'n=`cat n`; gh api repos/o/r/issues/$n/comments -f "$F"',
            'n=`cat n`; python3 "$G" api repos/o/r/issues/$n')
        # Other commands on the line, none with a field option given a
        # <key>=<value>.
        for other in ("awk -F= 'NR==1'", "awk -F'=' '{print $2}'", "awk -F '=' '{print $2}'", "grep -f names",
                      "curl -fsSL 'https://x/?a=b'", 'rm -f "$t"; x=1', "sort --input-format=x",
                      "cut --fields=1"):
            self.assert_no_post(f"n=`cat n`; gh api repos/o/r/issues/$n | {other}")

    # @scenario gh-post: An unsplit line whose api may send text is unreadable
    def test_an_api_that_may_send_text_in_a_line_it_cannot_split(self):
        self.assert_unread('q=`cat q`; gh api -X GET search/issues -f q="$q"',
                           't="$(gh api repos/o/r/git/trees --input t.json)"')
        for field in ("-F body=@c.md", "-fbody=hi", "-f 'body=hi'", "-f $'body=hi'", '-f "$K=$V"', "-f \\\n body=hi", "-f labels[]=x",
                      "--field body=hi", "--field=body=hi", "--raw-field body=hi", "--raw-field='body=hi'",
                      "--input=c.json"):
            self.assert_unread(f"n=`cat n`; gh api repos/o/r/issues/$n/comments {field}",
                               f'n=`cat n`; python3 "$G" api repos/o/r/issues/$n/comments {field}')
        self.assert_unread("n=`cat n`; gh api repos/o/r/issues/$n/comments -f=body=hi")
        # A field quoted with escaped quotes, inside a double-quoted string.
        self.assert_unread('u="`gh api repos/o/r/issues/5/comments -f \\"body=$b\\" --jq .html_url`"')


class LineEndings(Reader):
    """A body file is read as the tool sends it: gh and linear-app send its
    bytes, carriage returns included; discord-bot opens it with newline
    conversion, so each CRLF or lone CR goes out as LF."""

    # @scenario gh-post: A canonical gh post is read
    # @scenario gh-post: A Linear post or edit is read from its file
    def test_gh_and_linear_send_carriage_returns(self):
        (self.dir / "crlf.md").write_bytes(b"Open questions:\r\n\r- Ship it?\r\n")
        sent = "Open questions:\r\n\r- Ship it?\r\n"
        self.assertEqual(self.bodies("gh pr comment 5 --body-file crlf.md"), [sent])
        self.assertEqual(self.bodies("python3 /abs/linear_app.py post --issue ENG-5 --body-file crlf.md"),
                         [sent])

    # @scenario gh-post: A Discord post or edit is read from its file
    def test_discord_sends_line_feeds(self):
        (self.dir / "crlf.md").write_bytes(b"Open questions:\r\n\r- Ship it?\r\n")
        self.assertEqual(self.bodies("python3 /abs/discord_bot.py post --channel ops --message-file crlf.md"),
                         ["Open questions:\n\n- Ship it?\n"])


class FifoBody(Reader):
    # A pipe is no regular file: gh would read from it text the post hook
    # cannot see.
    # @scenario gh-post: A gh post in any other form is unreadable
    def test_a_body_file_that_is_a_pipe_is_not_read(self):
        fifo = self.dir / "pipe.md"
        os.mkfifo(fifo)

        def feed():
            with open(fifo, "w") as f:
                f.write("Ship it?")
        threading.Thread(target=feed, daemon=True).start()
        found = self.read("gh pr comment 5 --body-file pipe.md")
        self.assertIsInstance(found, Unreadable)


class UnreadVariables(Reader):
    # @scenario gh-post: A script path from a substitution clearly posts as discord-bot's or linear-app's would
    # On a line naming discord-bot's or linear-app's script, a variable
    # set to `$(…)` hides which script runs, so a call through it clearly
    # posts, and the reader reports it unreadable, when its subcommand
    # would make either script post. The checks below cover each form of
    # such a call, and nearby lines that send no post.
    def test_a_script_path_from_a_substitution(self):
        for command in ('L=$(ls /abs/discord_bot.py); python3 "$L" post --channel ops --message-file m.md',
                        'L=$(ls /abs/linear_app.py); python3 "$L" post --issue ENG-5 --body-file c.md',
                        'export L=$(ls /abs/discord_bot.py); python3 "$L" edit --message-id 9 '
                        '--message-file m.md'):
            with self.subTest(command=command):
                found = self.read(command)
                self.assertIsInstance(found, Unreadable)
                assert isinstance(found, Unreadable)
                self.assertIn("Assign the variable in the same command", found.why)
        # Each line below names discord_bot.py, so the rule applies. A
        # command that is not only assignments, such as echo, sets no
        # variable, and a literal path to a script of no skill is a word
        # the reader can read.
        self.assert_no_post('echo /abs/discord_bot.py; echo L=$(date); python3 "$L" post --message-file m.md',
                            'echo /abs/discord_bot.py; D=/abs/other.py; python3 "$D" post --message-file m.md')
        # Such a call is unreadable too with python's options before the
        # variable, or with the variable run as the command.
        for call in ('python3 -I -B "$L"', '"$L"'):
            found = self.read(f'L=$(ls /abs/discord_bot.py); {call} post --message-file m.md')
            assert isinstance(found, Unreadable)
            self.assertIn("Assign the variable in the same command", found.why)
        # thread, a subcommand that posts for discord-bot alone, still makes
        # the call a post, though the reader cannot tell which script runs.
        self.assertIsInstance(self.read('L=$(ls /abs/discord_bot.py); python3 "$L" thread --message-id 9 '
                                        '--name x'), Unreadable)
        # A subcommand that posts nothing is no post. Nor is a line whose
        # text holds the name of neither discord-bot's nor linear-app's
        # script: the reader lets any line naming no post command through
        # unread.
        self.assert_no_post('L=$(ls /abs/discord_bot.py); python3 "$L" read --channel ops',
                            'L=$(cat path.txt); python3 "$L" post --message-file m.md')


class Discord(Reader):
    # @scenario gh-post: A Discord post or edit is read from its file
    def test_post_and_edit(self):
        for verb in ("post --channel ops", "edit --message-id 9"):
            with self.subTest(verb=verb):
                found = self.read(f"python3 /abs/discord_bot.py --identity relay {verb} "
                                  "--message-file m.md")
                self.assertEqual(found, [Post(
                    f"discord-bot {verb.split()[0]} --message-file m.md", "User says: yes",
                    "discord")])
        self.assertEqual(self.bodies(
            "D=/abs/discord_bot.py; python3 $D post --message-file m.md --reply-to 5"),
            ["User says: yes"])
        self.assert_unreadable("cd x && python3 /abs/discord_bot.py --identity relay post "
                               "--channel ops --message-file m.md")

    # Any way but one --message-file naming a file that exists.
    # @scenario gh-post: A Discord message given any other way is unreadable
    def test_other_ways(self):
        self.assert_unreadable(
            "python3 /abs/discord_bot.py post --message yes",
            "printf 'User says: yes' | python3 /abs/discord_bot.py post --message -",
            "python3 /abs/discord_bot.py post --message=yes",
            "python3 /abs/discord_bot.py post --message-file -",
            "python3 /abs/discord_bot.py post --message-file=m.md",
            "python3 /abs/discord_bot.py post --message-file m.md --message-file c.md",
            "python3 /abs/discord_bot.py post --message-file m.md --message x",
            "python3 /abs/discord_bot.py post --message-file missing.md",
            "python3 /abs/discord_bot.py post --message-file 'm$X.md'",
            "python3 /abs/discord_bot.py post --message-file m.md < c.md",
            "python3 -I /abs/discord_bot.py post --message-file m.md",
            'D=/abs/discord_bot.py; unset D; python3 "$D" post --message-file m.md',
            "python3 /abs/discord_bot.py --ident relay post --message-file m.md")

    # @scenario gh-post: A Discord delete or read is no post
    def test_calls_that_post_no_text(self):
        self.assert_no_post("python3 /abs/discord_bot.py delete --message-id 9",
                            "python3 /abs/discord_bot.py read --limit 5",
                            "cd x && python3 /abs/discord_bot.py read --limit 5")

    # @scenario gh-post: A thread's name is a title
    def test_a_thread_s_name(self):
        self.assertEqual(self.read("python3 /abs/discord_bot.py thread --message-id 9 --name Retries"),
                         [Post("discord-bot thread --name", "Retries", "discord", title=True)])
        self.assertEqual(self.titles("python3 /abs/discord_bot.py --identity relay thread "
                                     "--channel 1 --name Retries"), ["Retries"])
        self.assert_unreadable(
            "python3 /abs/discord_bot.py thread --message-id 9 --name=Retries",
            "python3 /abs/discord_bot.py thread --message-id 9 --name a --name b",
            "python3 /abs/discord_bot.py thread --message-id 9 --na x",
            "python3 /abs/discord_bot.py thread --message-id 9 --name -x",
            "python3 /abs/discord_bot.py thread --message-id 9 --message-id 8 --name a",
            "python3 /abs/discord_bot.py thread --message-id 9",
            "cd x && python3 /abs/discord_bot.py thread --message-id 9 --name Retries",
            "python3 -m discord_bot thread --message-id 9 --name Retries",
            "python3 /abs/discord_bot.py thread --message-id 9 --identity relay --name Retries")

    # @scenario gh-post: A discord-bot post outside the reader's form is unreadable
    def test_outside_the_form(self):
        self.assert_unreadable("/abs/discord_bot.py post --message-file m.md")

    # A call of discord-bot's or linear-app's script through a variable
    # holding its path, with python's options before the variable or with
    # the variable run as the command, is unreadable: the reader reads
    # neither form, so it quotes the call in the reason.
    # @scenario gh-post: A discord-bot post outside the reader's form is unreadable
    def test_a_script_variable_after_options_or_run_alone(self):
        for script, verb in (("discord_bot.py", "post --channel ops --message-file m.md"),
                             ("linear_app.py", "edit --comment 9 --body-file m.md")):
            for call in ('python3 -I -B "$D"', 'python3 -X dev -W error "$D"', '"$D"', '"${D}"'):
                command = f"D=/abs/{script}; {call} {verb}"
                with self.subTest(command=command):
                    found = self.read(command)
                    self.assertIsInstance(found, Unreadable)
                    assert isinstance(found, Unreadable)
                    self.assertIn(f"`{call} {verb}`", found.why)
        # So is a call of github-app's script that way, and one with python
        # named with its version. When a script's path follows a variable
        # run as the command, the variable is python, and the call runs
        # discord-bot's script in a form the reader does not read.
        for command in ('G=/abs/github_app.py; "$G" gh pr comment 1 --body-file m.md',
                        'G=/abs/github_app.py; python3 -I "$G" gh pr comment 1 --body-file m.md',
                        'D=/abs/discord_bot.py; python3.12 "$D" post --message-file m.md',
                        'PY=$(command -v python3); "$PY" /abs/discord_bot.py post --message-file m.md'):
            with self.subTest(command=command):
                found = self.read(command)
                assert isinstance(found, Unreadable)
                self.assertIn("is not one of the forms the hook reads", found.why)
        # "$C" is -c's code, not a script, so the reason is not that "$C"
        # is unassigned; the gh post it holds is still unreadable.
        found = self.read('python3 -c "$C" gh pr comment 1 --body x')
        assert isinstance(found, Unreadable)
        self.assertNotIn("is not assigned", found.why)
        # Fed by a pipe, the reason names the call by its script's file name.
        found = self.read('D=/abs/discord_bot.py; echo x | "$D" post --message-file m.md')
        assert isinstance(found, Unreadable)
        self.assertIn("`discord_bot.py` posts and reads a pipe", found.why)
        # A subcommand that posts nothing is no post, though `post` follows
        # as an option's value; nor is a variable passed as -X's value; nor
        # a call under time, since the reader reads no command run through
        # another command.
        self.assert_no_post('D=/abs/discord_bot.py; python3 -I "$D" read --channel ops',
                            'D=/abs/discord_bot.py; "$D" read --channel post',
                            'D=/abs/discord_bot.py; python3 -X "$D" x.py post',
                            'D=/abs/discord_bot.py; time "$D" post --message-file m.md')

    # A word names discord-bot's module when, with any leading -m dropped,
    # it is discord_bot or discord_bot.__main__, or either after a dotted
    # prefix; a word going on past those names nothing. A named module
    # running a post subcommand is outside the reader's form, so unreadable.
    # @scenario gh-post: A discord-bot post outside the reader's form is unreadable
    def test_the_module_s_names(self):
        self.assert_unreadable(
            "python3 -m pkg.discord_bot post --message hi",
            "python3 -m discord_bot.__main__ edit --message-id 1 --message x",
            "python3 -m scripts.discord_bot.__main__ post --message x",
            "python3 -mdiscord_bot post --message hi",
            "python3 -m foo-bar.discord_bot post --message hi",
            "python3 -m discord_bot\\\n  post --message hi")
        self.assertTrue(post_reader._discord_words("python3 -m pkg.discord_bot.__main__ post"))
        self.assertTrue(post_reader._discord_words("python3 -mdiscord_bot post"))
        self.assertFalse(post_reader._discord_words('git commit -m "discord_bot: edit it"'))
        self.assertFalse(post_reader._discord_words("python3 -m discord_bot_x post"))
        self.assert_no_post('git commit -m "discord_bot: edit the thread code"',
                            "python3 -m pkg.discord_bot read --channel x")


class LinearApp(Reader):
    # @scenario gh-post: A Linear post or edit is read from its file
    def test_post_and_edit(self):
        for verb in ("post --issue ENG-5", "edit --comment 9"):
            with self.subTest(verb=verb):
                found = self.read(f"python3 /abs/linear_app.py --identity answers-bot {verb} "
                                  "--body-file m.md")
                self.assertEqual(found, [Post(
                    f"linear-app {verb.split()[0]} --body-file m.md", "User says: yes",
                    "linear")])
        self.assertEqual(self.bodies(
            "L=/abs/linear_app.py; python3 $L post --body-file m.md --issue ENG-5"),
            ["User says: yes"])
        self.assertEqual(self.bodies(
            "python3 /abs/linear_app.py --identity=a post --issue ENG-5 --body-file m.md"),
            ["User says: yes"])
        self.assert_unreadable("cd x && python3 /abs/linear_app.py --identity answers-bot post "
                               "--issue ENG-5 --body-file m.md")

    # @scenario gh-post: A Linear comment given any other way is unreadable
    def test_any_other_way(self):
        self.assert_unreadable(
            "python3 /abs/linear_app.py post --issue ENG-5 --body c.md",
            "python3 /abs/linear_app.py post --issue ENG-5 --body-file=c.md",
            "printf 'User says: yes' | python3 /abs/linear_app.py post --issue ENG-5 "
            "--body-file /dev/stdin",
            "python3 /abs/linear_app.py post --issue ENG-5 --body-file /dev/stdin",
            "python3 /abs/linear_app.py post --issue ENG-5 --body-file a.md --body-file b.md",
            "python3 /abs/linear_app.py post --issue ENG-5 --body-file c.md --body x",
            "python3 /abs/linear_app.py post --issue ENG-5 --body-file missing.md",
            "python3 /abs/linear_app.py post --issue ENG-5 --body-file .",
            "python3 /abs/linear_app.py post --issue ENG-5",
            "python3 /abs/linear_app.py post --issue ENG-5 --body-file",
            "python3 /abs/linear_app.py post --issue ENG-5 --body-file 'c$X.md'",
            "python3 /abs/linear_app.py post --issue ENG-5 --body-file c.md < m.md",
            "python3 -I /abs/linear_app.py post --issue ENG-5 --body-file c.md",
            'L=/abs/linear_app.py; unset L; python3 "$L" post --issue ENG-5 --body-file c.md',
            "python3 -m linear_app post --issue ENG-5 --body-file c.md",
            "python3 -mpkg.linear_app.__main__ edit --comment 9 --body-file c.md")

    # A link to standard input reached through a file in the folder is a device too.
    # @scenario gh-post: A Linear comment given any other way is unreadable
    def test_a_link_to_a_device(self):
        (self.dir / "in.md").symlink_to("/dev/stdin")
        self.assert_unreadable("python3 /abs/linear_app.py post --issue ENG-5 --body-file in.md")

    # linear-app's parser takes the subcommand after a `--`, so the call posts.
    # @scenario gh-post: A linear-app post outside the reader's form is unreadable
    def test_a_separator_before_the_subcommand(self):
        self.assert_unreadable(
            "python3 /abs/linear_app.py -- post --issue E --body-file m.md",
            "python3 /abs/linear_app.py --identity x -- post --issue E --body-file m.md",
            "echo hi && python3 /abs/linear_app.py -- post --issue E --body-file m.md",
            "python3 /abs/discord_bot.py -- post --channel 1 --message-file m.md")

    # A path set by export or declare still names the script, so the post is
    # not passed unread.
    # @scenario gh-post: A linear-app post outside the reader's form is unreadable
    def test_a_script_path_exported_first(self):
        self.assert_unreadable(
            'export L=/abs/linear_app.py; python3 "$L" post --issue E --body-file m.md',
            'declare L=/abs/linear_app.py && python3 "$L" edit --comment 9 --body-file m.md',
            'export D=/abs/discord_bot.py; python3 "$D" post --channel 1 --message-file m.md')

    # @scenario gh-post: A Linear post or edit is read from its file
    def test_forms_beside_the_canonical_one_that_still_read(self):
        for command in (
                'L=/abs/linear_app.py; D=/abs/discord_bot.py && python3 "$L" post --issue E '
                "--body-file m.md",
                "python3 /abs/linear_app.py post --issue - --body-file m.md"):
            with self.subTest(command=command):
                self.assertEqual(self.bodies(command), ["User says: yes"])

    # @scenario gh-post: A Linear post or edit is read from its file
    def test_no_working_directory(self):
        # A payload with no cwd: an absolute path is read, and a missing
        # relative one is unreadable, with no exception.
        found = post_reader.read_command(f"python3 /abs/linear_app.py post --issue E --body-file "
                                         f"{self.dir / 'm.md'}", None)
        assert isinstance(found, list)
        self.assertEqual([p.body for p in found], ["User says: yes"])
        self.assertIsInstance(post_reader.read_command(
            "python3 /abs/linear_app.py post --issue E --body-file no-such-file.md", None), Unreadable)

    # The hook's own standard input may be a regular file; a path reaching
    # it is still no body file.
    # @scenario gh-post: A Linear comment given any other way is unreadable
    def test_standard_input_from_a_regular_file(self):
        (self.dir / "in.md").symlink_to("/dev/stdin")
        (self.dir / "payload").write_text("hook payload")
        script = ("import sys; sys.path.insert(0, sys.argv[1]); import post_reader as p\n"
                  "for f in ('in.md', '/dev/stdin'):\n"
                  "    r = p.read_command('python3 /abs/linear_app.py post --issue E --body-file ' + f, sys.argv[2])\n"
                  "    print(type(r).__name__)\n")
        with open(self.dir / "payload", encoding="utf-8") as stdin:
            done = subprocess.run([sys.executable, "-I", "-c", script, str(pathlib.Path(__file__).parent),
                                   str(self.dir)], stdin=stdin, capture_output=True, text=True, check=True)
        self.assertEqual(done.stdout.split(), ["Unreadable", "Unreadable"])

    # @scenario gh-post: A Linear delete or check is no post
    def test_words_that_only_look_like_a_script_or_its_post(self):
        self.assert_no_post(
            'echo L=/abs/linear_app.py; python3 "$L" post --issue E --body-file m.md',
            'D=/abs/discord_bot.py; unset D; python3 "$D" read --channel post',
            'L=/abs/linear_app.py; unset L; python3 "$L" delete --comment edit',
            'L=/abs/linear_app.py; unset L; python3 "$L" check edit')

    # @scenario gh-post: A Linear delete or check is no post
    def test_delete_and_check(self):
        self.assert_no_post("python3 /abs/linear_app.py delete --comment 9",
                            "python3 /abs/linear_app.py check",
                            "cd x && python3 /abs/linear_app.py --identity relay check",
                            "python3 -m linear_app delete --comment 9")

    # @scenario gh-post: A linear-app post outside the reader's form is unreadable
    def test_outside_the_form(self):
        self.assert_unreadable("/abs/linear_app.py post --issue ENG-5 --body-file c.md")

    # A word names linear-app's script or module by discord-bot's rule.
    # @scenario gh-post: The gh post verbs are a closed list
    def test_the_words_naming_it(self):
        self.assertTrue(post_reader._linear_words("python3 -m pkg.linear_app.__main__ post"))
        self.assertTrue(post_reader._linear_words("python3 /x/linear_app.py edit"))
        self.assertFalse(post_reader._linear_words('git commit -m "linear_app: edit it"'))
        self.assertFalse(post_reader._linear_words("python3 -m linear_app_x post"))
        self.assert_no_post('git commit -m "linear_app: edit the post code"')
        self.assert_unreadable("git commit -m \"$(cat <<'EOF'\nrun linear_app.py post\nEOF\n)\"")


class GhApiReads(Reader):
    # A gh api call in the form _api_read accepts.
    # @scenario gh-post: A plain read is a read
    def test_reads(self):
        self.assert_no_post(
            "gh api repos/{owner}/{repo}/pulls/5", "gh api 'search/issues?q=x'",
            "gh api search/issues?q=x", "gh api -X GET search/issues -f q=x",
            "gh api graphql -f query='{ viewer { login } }'",
            "gh api graphql -f query='query($n: Int) { viewer { login } }' -f n=1",
            'G=/abs/github_app.py && python3 "$G" gh api repos/o/r/pulls/5',
            "gh api repos/o/r/pulls --paginate --jq '.[].title'",
            "cd x && gh api repos/o/r/pulls/5 | jq .title")

    # @scenario gh-post: A gh api call in any other form is no read
    def test_other_forms(self):
        self.assert_unreadable(
            "gh api search/issues -f q=x", 'gh api -X "$M" repos/o/r/issues/5 -f a=b',
            "gh api graphql -f query='mutation { x }'", "gh api graphql -F query=@q.graphql",
            "gh api repos/o/r --input q.json", "gh api repos/o/r -F a=b",
            "gh api repos/o/r --field a=b", "gh api repos/o/r --raw-field a=b",
            "gh api graphql -f query='{ a }' -f query='mutation { b }'")
        # A call that sends no field and no --input, or that sets the method
        # GET, clearly posts nothing, however unusual its form.
        self.assert_no_post(
            "gh api repos/o/r/issues/5/comments $F", "gh api -X get search/issues -f q=x",
            "gh api -XGET search/issues", "gh api --method GET search/issues",
            "gh api -X 'GET' search/issues", "gh api -H 'Accept: x' repos/o/r/pulls/5",
            "gh api --header=x repos/o/r", "gh api repos/o/r/pulls/$N",
            "gh api --unknown x repos/o/r", "gh api repos/o/r repos/o/s", "gh api graphql",
            'gh api -X "$M" repos/o/r/issues/5', "gh api -X DELETE repos/o/r/issues/comments/9",
            "gh api /graphql -f query='{ viewer { login } }'",
            "gh api graphql -f query='{ a }' -F x=1",
            "cat a | xargs gh api repos/o/r/issues/5/comments")


class GhApiPosts(Reader):
    # @scenario gh-post: A canonical gh api post is read
    def test_canonical_posts(self):
        self.assertEqual(self.read("gh api repos/o/r/issues/5/comments -X POST --input c.json"),
                         [Post("gh api repos/o/r/issues/5/comments --input c.json body",
                               "Done.")])
        self.assertEqual(self.bodies("gh api repos/o/r/pulls/5/reviews -X POST --input r.json"),
                         ["ok", "Why?"])
        self.assertEqual(self.bodies("gh api -X POST --input c.json repos/o/r/issues"),
                         ["Done."])
        for endpoint, method in (
                ("issues", "POST"), ("issues/5", "PATCH"), ("issues/5/comments", "POST"),
                ("issues/comments/7", "PATCH"), ("pulls", "POST"), ("pulls/5", "PATCH"),
                ("pulls/5/comments", "POST"), ("pulls/comments/7", "PATCH"),
                ("pulls/5/reviews", "POST")):
            with self.subTest(endpoint=endpoint):
                self.assertEqual(self.bodies(
                    f"gh api repos/my-org/my.repo_1/{endpoint} -X {method} --input c.json"),
                    ["Done."])
                other = "PATCH" if method == "POST" else "POST"
                self.assert_unreadable(
                    f"gh api repos/o/r/{endpoint} -X {other} --input c.json")

    # @scenario gh-post: A gh api write in any other form is unreadable
    def test_other_writes(self):
        files = {"list.json": "[1]", "num.json": json.dumps({"body": 5}),
                 "none.json": json.dumps({"state": "closed"}),
                 "badtitle.json": json.dumps({"body": "x", "title": 5}), "bad.json": "{",
                 "dup.json": '{"body": "ok", "body": "other"}',
                 "rc.json": json.dumps({"body": "ok", "comments": [{"path": "a"}]}),
                 "rcs.json": json.dumps({"body": "ok", "comments": "x"})}
        for name, text in files.items():
            (self.dir / name).write_text(text)
        self.assert_unreadable(
            "gh api repos/o/r/issues/5/comments -f body=hi",
            "gh api /repos/o/r/issues/5/comments -X POST --input c.json",
            "gh api repos/{owner}/{repo}/issues/5/comments -X POST --input c.json",
            "gh api repos/o/r/issues/5/comments?x=1 -X POST --input c.json",
            "gh api repositories/1/issues/5/comments -X POST --input c.json",
            "gh api repos/o/r/issues/5/comments -X POST --input c.json -f x=1",
            "gh api -X POST repos/o/r/releases --input c.json",
            "gh api repos/o/../issues/5/comments -X POST --input c.json",
            "gh api repos/o/r/ISSUES/5/comments -X POST --input c.json",
            "gh api repos/o/r/issues/5/comments -X post --input c.json",
            "gh api repos/o/r/issues/5/comments --method POST --input c.json",
            "gh api repos/o/r/issues/5/comments -X POST --input=c.json",
            "gh api repos/o/r/issues/5/comments -X POST --input -",
            "gh api repos/o/r/issues/5/comments -X POST --input missing.json",
            "gh api repos/o/r/issues/5/comments -X POST -X POST --input c.json",
            *[f"gh api repos/o/r/pulls/5/reviews -X POST --input {name}" for name in files])
        # The canonical gh api form needs a body or title, so an issue edit
        # holding neither is unreadable, whatever else it changes.
        self.assert_unreadable("gh api repos/o/r/issues/5 -X PATCH --input none.json")

    # @scenario gh-post: A git data write sends no post
    def test_a_git_data_write_is_no_post(self):
        for kind in ("blobs", "trees", "commits", "refs", "tags"):
            self.assert_no_post(f"gh api repos/o/r/git/{kind} -X POST --input b.json")
        self.assert_no_post("python3 /abs/github_app.py api repos/o/r/git/blobs -X POST --input b.json")
        self.assert_no_post("gh api -X POST -H 'Accept: x' --input b.json repos/o/r/git/blobs",
                            "gh api --silent --method=POST --input=b.json repos/o/r/git/blobs",
                            "cd x && gh api repos/o/r/git/trees --input t.json --jq .sha",
                            "gh api 'repos/o/r/git/refs/x\ny' -f sha=a",
                            "gh api repos/$O/${N}/git/tags -f tag=v1",
                            "s=$(gh api repos/o/r/git/commits -f message=x --jq .sha)",
                            "gh api --header 'Accept: x' repos/o/r/git/blobs --input b.json",
                            "gh api repos/o/r/git/refs/heads/x -X PATCH -f sha=$(git rev-parse HEAD)")

    # @scenario gh-post: Each way of writing a git data endpoint sends no post
    def test_each_way_of_writing_a_git_data_endpoint(self):
        for endpoint in ("/repos/o/r/git/refs", '"repos/$R/git/refs/heads/$b"', "'repos/o/r/git/refs?x=1'",
                         "repos/$O/r/git/refs", "repos/o/$N/git/refs", "repos/$O/$N/git/refs",
                         "repos/{owner}/{repo}/git/refs"):
            self.assert_no_post(f"gh api {endpoint} -f sha=abc")

    # @scenario gh-post: A command that sends no body is no post
    # gh refuses a call with no endpoint, so such a call sends nothing.
    def test_a_call_with_no_endpoint(self):
        self.assert_no_post("gh api", "gh api --silent")

    # @scenario gh-post: A git data write with a substitution before its endpoint is unreadable
    # The splitter cuts the call at the `$(`, and its front looks like a post.
    def test_a_git_data_write_with_a_substitution_before_its_endpoint(self):
        self.assert_unreadable("gh api -f sha=$(git rev-parse HEAD) repos/o/r/git/refs/heads/x")

    # @scenario gh-post: A write to an endpoint not written as git data is unreadable
    # None of these endpoints has the form of GIT_DATA in post_reader.py.
    def test_a_write_not_written_as_git_data_is_unreadable(self):
        self.assert_unreadable('gh api "$E" -X POST --input b.json',
                               "gh api repos/git/blobs/issues -f title=x")
        self.assert_unreadable("gh api repos/o/r/git/refsx -f title=x", "gh api x/repos/o/r/git/refs -f title=x",
                               "gh api repos/$(cat r)/git/refs -f sha=a", "gh api repos/$R/issues -f title=git/refs",
                               "gh api --input repos/o/r/git/blobs repos/o/r/issues",
                               "gh api repos/o/r/issues -f title=x repos/o/r/git/refs")


class Regressions(Reader):
    # @scenario gh-post: A canonical gh api post is read
    # @scenario gh-post: A gh api write in any other form is unreadable
    def test_a_quoted_api_is_still_gh_api(self):
        self.assert_unreadable("gh 'api' repos/o/r/issues/5/comments -f body=x",
                               'cd x && gh "api" repos/o/r/issues/5/comments -f body=x',
                               "python3 /abs/github_app.py gh 'api' repos/o/r/issues/5/comments "
                               "-f body=x")
        self.assertEqual(self.bodies(
            'gh "api" -X POST repos/o/r/issues/5/comments --input c.json'), ["Done."])

    # A gh command other than gh pr, gh issue and gh api is outside what the
    # reader covers, even one that posts through an alias, so it passes
    # beside a post verb's words.
    # @scenario gh-post: A command that sends no body is no post
    def test_another_gh_command_beside_a_post_verb(self):
        self.assert_no_post("gh alias set c 'pr comment' && gh c 5 -b hi",
                            "gh alias set --clobber c 'pr comment 5 --body hi' ; gh c",
                            "gh release create v1 --notes 'see gh pr comment'")

    # The scenario counts a word whether quoted or not.
    # @scenario gh-post: The gh post verbs are a closed list
    def test_a_word_split_by_quotes_or_a_backslash_still_counts(self):
        self.assert_unreadable(
            "g\\h pr comment 5 --body hi",
            "gh pr co\\mment 5 --body hi", "gh a''pi repos/o/r/issues/5/comments -f body=hi",
            "python3 /abs/discord_bot.py p''ost --message yes",
            "python3 /abs/discord_bot.p''y post --message yes")
        # Every word literal, so the canonical form is read, as the shell joins it.
        for command in ("g''h pr comment 5 --body hi", "gh p''r comment 5 --body hi",
                        "gh pr com''ment 5 --body hi"):
            with self.subTest(command=command):
                self.assertEqual(self.bodies(command), ["hi"])

    # A long line is read within a hook's time limit.
    # @scenario gh-post: The gh post verbs are a closed list
    def test_a_long_line_is_judged_quickly(self):
        import time
        for line in ("echo '" + "gh pr " * 700 + "'", "echo '" + "gh issue " * 700 + "'",
                     "echo '" + "gh " * 1400 + "'",
                     "echo '" + "discord_bot.py " * 700 + "'"):
            start = time.monotonic()
            self.read(line)
            self.assertLess(time.monotonic() - start, 1.0, line[:30])


class Pinned(Reader):
    # @scenario gh-post: A post chained to another command is unreadable and the block names the forms
    def test_a_post_followed_by_another_command(self):
        self.assert_unreadable("gh pr comment 5 --body-file c.md && gh pr comment 6 --body x",
                               "gh pr comment 5 --body-file c.md && cd y")

    # The reader returns a result for a bare gh pr rather than raising.
    def test_input_into_a_bare_gh_pr(self):
        self.assertIsInstance(self.read("echo x | gh pr"), (NoPost, Unreadable))

    # @scenario gh-post: A command that sends no body is no post
    def test_an_attached_repo_before_the_noun(self):
        self.assert_no_post("gh --repo=o/r pr edit 5 --add-label spec",
                            "gh -Ro/r pr edit 5 --add-label spec",
                            "gh pr view 5 -c; echo 'next: gh pr comment'")
        self.assert_unreadable("gh --body hi pr comment 5")

    # @scenario gh-post: A gh post in any other form is unreadable
    def test_a_number_and_a_file_named_dash(self):
        (self.dir / "-").write_text("not what gh reads")
        self.assert_unreadable("gh pr comment \u0665 --body x", "gh pr comment 5 --body-file -")

    # @scenario gh-post: A canonical gh api post is read
    def test_comments_count_only_on_a_review(self):
        (self.dir / "f.json").write_text(json.dumps({"body": "ok", "comments": [{"body": "x"}]}))
        (self.dir / "g.json").write_text(json.dumps({"body": "ok", "comments": "x"}))
        for name in ("f.json", "g.json"):
            with self.subTest(name=name):
                self.assertEqual(self.bodies(
                    f"gh api repos/o/r/issues/5/comments -X POST --input {name}"), ["ok"])

    # @scenario gh-post: A gh api write in any other form is unreadable
    def test_input_that_is_a_json_string(self):
        (self.dir / "s.json").write_text(json.dumps("nobody"))
        self.assert_unreadable("gh api repos/o/r/issues/5/comments -X POST --input s.json")

    # @scenario gh-post: A Discord post or edit is read from its file
    def test_an_attached_message_id(self):
        self.assertEqual(self.bodies("python3 /abs/discord_bot.py edit --message-id=9 "
                                     "--message-file m.md"), ["User says: yes"])

    # @scenario gh-post: A Discord message given any other way is unreadable
    def test_a_message_file_with_no_file(self):
        self.assert_unreadable("python3 /abs/discord_bot.py post --message-file")

    # @scenario gh-post: A form the reader can't split exactly is unreadable
    def test_an_unsplittable_gh_api_line(self):
        self.assert_unreadable('gh api repos/o/r/issues/5/comments -f body="$(cat c.md)"')

    def test_input_into_a_group_with_a_gh_read(self):
        self.assert_no_post("echo x | { cat; gh pr view 5; }")

    # @scenario gh-post: A plain read is a read
    def test_a_read_whose_query_names_a_post_verb(self):
        self.assert_no_post("gh api 'search/issues?q=gh pr comment'")

    # @scenario gh-post: An MCP comment field is read
    def test_a_cursor_mcp_payload_with_a_launch_command(self):
        payload = {"tool_name": "add_issue_comment", "mcp_server_name": "github",
                   "command": "npx github-mcp", "tool_input": {"body": "x"}}
        self.assertEqual(post_reader.read_posts(payload, "cursor"), [Post("body", "x")])

    # @scenario gh-post: A Linear MCP comment and description are read
    def test_a_linear_body_that_is_not_text(self):
        self.assertIsInstance(self.payload("mcp__linear__save_comment", {"body": 123}),
                              Unreadable)


class Regressions2(Reader):
    # @scenario gh-post: A gh api call in any other form is no read
    def test_an_expansion_glued_to_api(self):
        # A word glued to api hides the call it makes; the reader guards
        # against mistakes, not a disguise, so such a call passes.
        self.assert_no_post(
            "E=' -X POST -f body=hello'; gh api$E repos/o/r/issues/5/comments",
            "gh api$E repos/o/r/issues/comments/9", "gh api${E} repos/o/r/pulls/5",
            'gh "api"$E repos/o/r/pulls/5',
            "python3 /abs/github_app.py gh api$E repos/o/r/issues/5/comments",
            "cat c.json | gh api$E repos/o/r/issues/5/comments")

    # @scenario gh-post: A form the reader can't split exactly is unreadable
    def test_a_word_split_by_ansi_c_quoting(self):
        self.assert_unreadable(
            "gh pr co$'mment' 5 --body x", "gh p$'r' comment 5 --body x",
            "gh a$'pi' -X POST repos/o/r/issues/comments/9 -f body=x")

    # @scenario gh-post: A canonical gh post is read
    def test_a_quoted_gh(self):
        self.assertEqual(self.bodies('"gh" pr comment 5 --body-file c.md'), ["text of c.md\n"])
        self.assert_unreadable("\\gh pr comment 5 --body x")


class Regressions3(Reader):
    # A gh read beside ANSI-C quoting sends no post.
    # @scenario gh-post: A form the reader can't split exactly is unreadable
    def test_ansi_c_quoting_beside_a_gh_read(self):
        self.assert_no_post("gh pr view 5 --json body --jq .body | tr $'\\n' ' '",
                            "gh pr list --search $'is:open'",
                            "gh pr view 5 && echo $'a\\tb'")


class Continuations(Reader):
    # A line continuation inside a word joins it; an escaped backslash or a
    # comment before a newline does not, so the next line is a command.
    # @scenario gh-post: A backslash-newline and a comment are read as nothing
    def test_a_continuation_inside_a_post_verb(self):
        self.assertEqual(self.bodies("gh pr co\\\nmment 5 --body x"), ["x"])
        self.assert_unreadable("gh pr co\\\nmment 5 --body `cat c.md`")

    # An apostrophe in a heredoc body is no quote to the shell, so the line
    # after it must still join across its backslash-newline.
    # @scenario gh-post: A backslash-newline and a comment are read as nothing
    def test_a_continuation_after_a_heredoc_apostrophe(self):
        self.assert_unreadable("cat <<EOF\nit's\nEOF\ng\\\nh pr comment 5 --body hi",
                               "cat <<'EOF'\nit's\nEOF\necho x\\\\\ng\\h pr comment 5 --body hi")

    # A substitution that runs no post sends none, whatever it holds.
    # @scenario gh-post: The gh post verbs are a closed list
    def test_a_quoted_substitution_holding_a_heredoc(self):
        self.assert_no_post(
            "git commit -m \"$(cat <<'EOF'\nFix the thing\n\nCo-Authored-By: X <x@y>\nEOF\n)\"",
            "git commit -m \"$(printf 'Fix #12\\n')\"",
            "echo \"$(git log -1 --format='%h # %s')\"",
            "x=$(git rev-parse HEAD#)")

    # A substitution that runs no post sends none, and a code span in a
    # single-quoted body is text.
    # @scenario gh-post: The gh post verbs are a closed list
    def test_substitutions_on_lines_with_no_post(self):
        self.assertEqual(self.bodies("gh pr comment 5 --body 'Use `foo` here.'"),
                         ["Use `foo` here."])
        self.assert_no_post("ver=v$(date +%s); gh release view $ver",
                            "gh api user > /tmp/u-$(date +%s).json",
                            "cd $(git rev-parse --show-toplevel)/sub && gh api user",
                            "git commit -qm 'Teach the reader about gh pr comment and `foo`'",
                            "git commit -m \"$(cat <<'EOF'\nFix the edge case\nEOF\n)\" && "
                            "git push origin HEAD:refs/heads/$(git branch --show-current)",
"echo 'a$(b # c)d'",
                            "git commit -m \"$(cat <<'EOF'\nSupport the 2)nd form\nEOF\n)\"",
                            "git tag v$(node -p \"require('./package.json').version\")",
                            "echo v$(echo '" + "(x) " * 100 + "')")


class Round5(Reader):
    # @scenario gh-post: A canonical gh post is read
    def test_edit_options_that_add_or_remove(self):
        self.assertEqual(self.bodies("gh pr edit 5 --add-reviewer alice --remove-label wip "
                                     "--title t --body-file body.md"), ["text of body.md\n"])
        self.assertEqual(self.bodies("gh issue edit 5 --add-assignee bob --remove-project P "
                                     "--remove-milestone --body hi"), ["hi"])
        # --remove-milestone takes no value, so the --body-file after it is an
        # option; it takes --body as its file, and the stray x is unreadable.
        self.assert_unreadable("gh pr edit 5 --remove-milestone --body-file --body x")
        # Reviewer options belong to pull requests, and the --add-… and
        # --remove-… options only to edit.
        self.assert_unreadable("gh issue edit 5 --add-reviewer alice --body hi",
                               "gh pr comment 5 --add-label x --body hi")

    # @scenario gh-post: A gh post in any other form is unreadable
    def test_new_is_no_canonical_verb(self):
        self.assert_unreadable("gh pr new --body x", "gh issue new --body x",
                               "gh issue edit 5 -t x", "gh issue edit 5 --title=x")

    # A tool whose server name holds github or linear, ignoring case, is
    # read as GitHub's or Linear's; one holding both is unreadable, whether
    # the name comes from the tool's name or, under Cursor, from
    # mcp_server_name.
    # @scenario gh-post: Any server name holding github or linear is read
    def test_any_server_name_holding_github_or_linear(self):
        for tool in ("mcp__GitHub__add_issue_comment", "mcp__plugin_x_github__add_issue_comment"):
            with self.subTest(tool=tool):
                self.assertEqual(self.payload(tool, {"body": "ok"}), [Post("body", "ok")])
        for tool in ("mcp__linear-server__save_comment", "mcp__Linear__save_comment"):
            with self.subTest(tool=tool):
                self.assertEqual(self.payload(tool, {"body": "ok"}),
                                 [Post("body", "ok", "linear")])
        self.assertIsInstance(self.payload("mcp__github_linear__save_comment", {"body": "ok"}),
                              Unreadable)
        self.assertIsInstance(post_reader.read_posts(
            {"tool_name": "save_comment", "mcp_server_name": "GitHub-Linear",
             "tool_input": {"body": "ok"}}, "cursor"), Unreadable)
        self.assertEqual(self.payload("mcp__other__github_linear", {"body": "ok"}), NoPost())

    # @scenario gh-post: An MCP comment field is read
    def test_the_claude_ai_github_prefix(self):
        self.assertEqual(self.payload("mcp__claude_ai_GitHub__add_issue_comment", {"body": "ok"}),
                         [Post("body", "ok")])

    # @scenario gh-post: A Linear MCP comment and description are read
    def test_the_claude_ai_linear_prefix(self):
        self.assertEqual(self.payload("mcp__claude_ai_Linear__save_comment", {"body": "ok"}),
                         [Post("body", "ok", "linear")])

    # @scenario gh-post: The text options are a closed list
    def test_a_short_group_holding_a_text_letter(self):
        self.assert_unreadable("cd x && gh pr edit 5 -db x")
        self.assertEqual(post_reader.TEXT_LONG, {
            "body", "body-file", "title", "fill", "fill-first", "fill-verbose", "template",
            "recover", "comment", "editor", "web"})
        self.assertEqual(post_reader.TEXT_SHORT, set("bFtcfTew"))

    # @scenario gh-post: A command that sends no body is no post
    def test_input_into_a_gh_command_that_sends_no_text(self):
        self.assert_no_post("cat c.md | gh pr view 5", "cat c.md | gh issue view 5",
                            "cat c.md | gh pr merge 5")
        self.assert_unreadable("cat c.md | gh pr comment 5 --body-file -")

    # A command run through a variable names no gh, so it passes unread.
    # @scenario gh-post: A gh command off the list passes unread
    def test_gh_held_in_a_variable(self):
        self.assert_no_post("$X pr comment 5 --body 'Should retries back off?'")

    # @scenario gh-post: A Discord message given any other way is unreadable
    def test_a_message_file_given_another_way(self):
        self.assert_unreadable("python3 /abs/discord_bot.py post --message-file=m.md",
                               "python3 /abs/discord_bot.py post --message-file m.md "
                               "--message-file b.md",
                               "python3 -m discord_bot post --message-file m.md")

    # @scenario gh-post: A discord-bot post outside the reader's form is unreadable
    def test_discord_bot_as_a_word_counts_as_gh(self):
        self.assert_unreadable("echo hi && python3 -m discord_bot post --message-file m.md")
        self.assert_no_post("true; cat discord_bot post")
        # The post word must be a word of its own in the same simple command;
        # a quoted string is one word.
        self.assert_no_post("echo 'python3 -m discord_bot post'", "ls discord_bot",
                            "cat discord_bot.py; echo post")


class LinearWrites(Reader):
    # @scenario gh-post: A Linear write call holding no text sends no post
    def test_a_write_holding_no_text(self):
        for tool, given in (
                ("mcp__linear__save_project",
                 {"id": "P-ENG-12", "state": "completed", "targetDate": "2026-12-01"}),
                ("mcp__linear__update_diff",
                 {"urlOrId": "ENG-5", "statusAction": "markReadyForReview",
                  "addedReviewRequests": [{"user": "alice"}]}),
                ("mcp__linear__submit_diff_review", {"urlOrId": "ENG-5", "decision": "approved"}),
                ("mcp__linear__save_project", {"id": "P-1", "priority": 2, "archived": None}),
                ("mcp__linear__get_issue", {"id": "A-1", "query": "Should retries back off?"})):
            with self.subTest(tool=tool, given=given):
                self.assertEqual(self.payload(tool, given), NoPost())

    # @scenario gh-post: A Linear write call holding text is unreadable
    def test_a_write_holding_text(self):
        for tool, given in (
                ("mcp__linear__save_document", {"content": "Done?"}),
                ("mcp__linear__save_status_update", {"body": "Done?"}),
                ("mcp__linear__save_release_note",
                 {"id": "R-1", "patch": [{"op": "append", "text": "Done?"}]}),
                ("mcp__linear__create_attachment_from_upload",
                 {"issue": "A-1", "assetUrl": "https://x/y"}),
                ("mcp__linear__submit_diff_review", {"urlOrId": "ENG-5", "body": "Done?"}),
                ("mcp__claude_ai_Linear__save_document", {"content": "Done?"})):
            with self.subTest(tool=tool):
                self.assertIsInstance(self.payload(tool, given), Unreadable)

    # @scenario gh-post: The no-text list names keys that hold no text
    def test_the_key_a_string_sits_under(self):
        self.assertEqual(post_reader._text_keys(  # pyright: ignore[reportPrivateUsage]
            {"addTeams": ["a", "b"], "addedIssueLinks": [{"issue": "A-1"}],
             "patch": [{"text": "x"}]}), {"text"})
        self.assertEqual(len(post_reader.NO_TEXT_KEYS), 45)
        self.assertIn("removedIssueLinks", post_reader.NO_TEXT_KEYS)
        self.assertNotIn("assetUrl", post_reader.NO_TEXT_KEYS)


class Titles(Reader):
    # @scenario gh-post: A gh post's title is read
    def test_a_gh_post_s_title(self):
        self.assertEqual(self.titles("gh pr create --title t --body-file body.md"), ["t"])
        self.assertEqual(self.read("gh issue edit 5 --title 'Rename it?'"),
                         [Post("gh issue edit --title", "Rename it?", title=True)])
        # A create still needs a body, and so does every verb but edit; a
        # title-only edit after another command is no canonical form.
        self.assert_unreadable("gh pr create --title t", "gh pr comment 5 --title t",
                               "cd x && gh issue edit 5 --title t")

    # @scenario gh-post: A title alone is returned as a title
    def test_a_title_alone(self):
        self.assertEqual(self.read("gh pr edit 5 --title 'Retry?'"),
                         [Post("gh pr edit --title", "Retry?", title=True)])

    # @scenario gh-post: A canonical gh api post is read
    def test_a_gh_api_post_s_title(self):
        (self.dir / "title.json").write_text(json.dumps({"title": "Retry?"}))
        (self.dir / "badtitle.json").write_text(json.dumps({"body": "x", "title": 5}))
        self.assertEqual(self.read("gh api repos/o/r/issues/5 -X PATCH --input title.json"),
                         [Post("gh api repos/o/r/issues/5 --input title.json title", "Retry?",
                               title=True)])
        self.assert_unreadable("gh api repos/o/r/issues/5 -X PATCH --input badtitle.json")

    # The scenario's last case reads a GitHub MCP tool's title.
    # @scenario gh-post: An MCP comment field is read
    def test_a_github_mcp_title(self):
        self.assertEqual(self.payload("mcp__github__create_issue",
                                      {"title": "Retries?", "body": "ok"}),
                         [Post("title", "Retries?", title=True), Post("body", "ok")])
        # A blank title holds no text, so it is left out.
        self.assertEqual(self.payload("mcp__github__create_issue", {"title": "  ", "body": "b"}),
                         [Post("body", "b")])

    # @scenario gh-post: A Linear write call's titles, names, summary and description are read
    def test_linear_titles_and_summary_text(self):
        self.assertEqual(
            self.payload("mcp__linear__save_project",
                         {"id": "P-1", "name": "Retries?", "summary": "Should retries back off?"}),
            [Post("name", "Retries?", "linear", title=True),
             Post("summary", "Should retries back off?", "linear", summary_text=True)])
        self.assertEqual(
            self.payload("mcp__linear__save_milestone",
                         {"project": "P-1", "name": "Beta", "description": "Ship it?"}),
            [Post("name", "Beta", "linear", title=True),
             Post("description", "Ship it?", "linear", summary_text=True)])
        self.assertEqual(self.payload("mcp__linear__update_diff",
                                      {"urlOrId": "ENG-5", "title": "Done?"}),
                         [Post("title", "Done?", "linear", title=True)])
        # A blank name or summary holds no text, so it is left out.
        self.assertEqual(self.payload("mcp__linear__save_project", {"name": "  "}), NoPost())
        # A save_issue whose only text is its title gives that title; its
        # description is summary text.
        self.assertEqual(self.payload("mcp__linear__save_issue", {"id": "X-1", "title": "New"}),
                         [Post("title", "New", "linear", title=True)])
        found = self.payload("mcp__linear__save_issue", {"description": "x"})
        self.assertEqual(found, [Post("description", "x", "linear", summary_text=True)])

if __name__ == "__main__":
    unittest.main()


class ClearlyPostsAnyForm(Reader):
    # A command that clearly posts but is none of the canonical whole-line
    # forms is unreadable, however it is written.
    # @scenario gh-post: A gh post in any other form is unreadable
    def test_a_command_that_clearly_posts(self):
        self.assert_unreadable(
            'GH_TOKEN=x gh pr comment 5 --body x',
            'GH_HOST=h GH_REPO=o/r gh issue create --title t --body b',
            'GH_TOKEN=x gh pr create --fill',
            'cd x && GH_REPO=o/r gh pr comment 5 --body x',
            '(GH_REPO=o/r gh pr comment 5 --body x)',
            'if FOO=1 gh pr comment 5 --body x; then :; fi',
            'echo $(GH_TOKEN=x gh pr comment 5 --body x)',
            'GH_TOKEN=x gh api repos/o/r/issues/1/comments -f body=x',
            "GH_TOKEN=x gh api graphql -f query='mutation{a}'",
            'GH_TOKEN=x python3 ~/x/github_app.py gh pr comment 5 --body x --foo',
            'GH_TOKEN=x python3 discord_bot.py post --channel 1 --message hi',
            'DISCORD_X=1 python3 -m discord_bot post --channel 1 --message hi',
            'python3 ~/x/github_app.py gh pr comment 5 --body "$(cat c.md)"',
            'python3 ~/x/github_app.py gh pr comment 5 --body `cat c.md`',
            "python3 ~/x/github_app.py gh pr comment 5 --body $'a\\nb'",
            'python3 ~/x/github_app.py gh api repos/o/r/issues/1/comments -f body="$(cat c.md)"',
            'python3 ~/x/github_app.py --identity a gh pr review 5 --approve -b "$(cat c.md)"',
            'G=~/x/github_app.py; python3 "$G" gh pr comment 5 --body "$(cat c.md)"',
            "python3 ~/x/github_app.py gh pr comment 5 --body x # it's fine",
            'python3.12 discord_bot.py post --channel 1 --message hi',
            'python3.12 ~/x/github_app.py gh pr comment 5 --body x --foo',
            'gh pr -R o/r comment 5 --body x',
            'gh pr comment 5 $FLAGS',
            'gh $N comment 5 --body x',
            'gh --body hi pr comment 5',
            "gh pr comment 5 --body 'Hi' -R o/r --foo",
            "gh --repo=o/r pr comment 5 --body x", "gh pr --repo=o/r comment 5 --body x",
            "gh pr -Ro/r comment 5 --body x")

    # A command that sends no text the reader covers passes, however it is
    # written.
    # @scenario gh-post: A command that sends no body is no post
    def test_a_command_that_sends_no_text(self):
        self.assert_no_post(
            'gh pr merge 5 --body x',
            'gh pr merge 5 -b x --squash',
            'gh pr merge 5 -t s',
            'gh pr merge $N --squash --body "$B"',
            'gh label create pr -c red',
            'gh run list -w pr -b main',
            'gh pr close $N',
            'gh pr reopen $N',
            'gh pr review $N --approve',
            'gh issue close $N --reason completed',
            'gh pr edit $N --add-label x',
            'gh pr edit $N --base main',
            'gh pr edit $N --remove-milestone',
            'gh api -XGET search/issues -f q=x',
            'gh api --method=GET repos/o/r/issues -f state=open',
            "gh api graphql -F owner=o -f query='query($owner:String!){a}'",
            "gh api graphql --raw-field query='query{viewer{login}}'",
            "timeout 10 gh api graphql -f query='query{viewer{login}}'",
            'env gh api repos/o/r/pulls -X GET -f state=open',
            "bash -c 'gh api repos/o/r/pulls -X GET -f state=open'",
            'gh api repos/o/r/git/refs/heads/x -X DELETE',
            'python3 -m pytest discord_bot.py -k edit',
            'gh pr edit 5 --add-label $L')

    # A post is unreadable after a leading assignment, through a skill's
    # script run directly or by python, or with a substituted or expanded
    # body or graphql query.
    # @scenario gh-post: A gh post in any other form is unreadable
    def test_a_skill_script_or_substitution_that_clearly_posts(self):
        self.assert_unreadable(
            'GH_TOKEN="$(python3 ~/x/github_app.py token)" gh pr comment 5 --body x',
            'GH_TOKEN="$(python3 ~/x/github_app.py token)" gh pr comment 5 --body-file c.md',
            'GH_TOKEN="$(gh auth token)" gh pr create --title x --body-file b.md',
            'B="$(cat c.md)" gh pr comment 5 --body "$B"',
            'X="$(pwd)" python3 ~/x/github_app.py gh pr comment 5 -b x',
            'x="$(pwd)" python3 ~/x/discord_bot.py post --channel 1 --message hi',
            'X="`pwd`" gh pr comment 5 -b x',
            '~/x/github_app.py gh pr comment 5 -b "x"',
            '~/x/github_app.py gh pr comment 5 --body-file c.md',
            './github_app.py gh api repos/o/r/issues/5/comments -f body=x',
            'python3 -X utf8 ~/x/discord_bot.py post --channel 1 --message hi',
            'python3 -W ignore ~/x/discord_bot.py post --channel 1 --message hi',
            'gh pr create --title t --body "$(cat <<\'X\'\nUses `gh api` reads\nX\n)"',
            'gh api graphql -f query="$Q"',
            'gh api graphql -F query=@q.graphql -F n=1')

    # Text that only mentions a post: a search pattern, other commands'
    # data, a script that is neither skill's, a graphql read.
    # @scenario gh-post: A command that sends no body is no post
    def test_text_that_only_mentions_a_post(self):
        self.assert_no_post(
            'find . -name \'*.py\' | xargs grep -n "gh pr comment"',
            'find . -name "*.md" | xargs grep -l "gh pr comment -b"',
            'xargs grep -l "gh pr edit -t" < files.txt',
            'xargs -n1 echo < list.txt | grep "gh pr comment"',
            'timeout 5 grep -r "gh pr comment -b" .',
            "find . -name '*.md' -exec grep -l 'gh pr create --fill' {} +",
            'ssh host \'grep -r "gh pr comment -b" /x\'',
            'bash -c \'grep -r "gh pr comment -b" .\'',
            'sh -c "rg \'gh issue create -t\'"',
            'uv run pytest -k "gh pr comment -b"',
            'bash scripts/release.sh --notes "use gh pr create -t"',
            "bash -c 'echo gh pr comment 5 -b x'",
            'gh api graphql -f query="query { repository(owner: \\"o\\", name: \\"r\\") { id } }"',
            "gh api graphql -f query='query($n:Int!){a}' -F n=$N",
            'gh api graphql -f owner="$OWNER" -f query=\'query{a}\'',
            'bash notes.sh "gh pr comment 5 --body x"',
            'D=~/x/tool.py; gh pr view 1; python3 "$D" post --message "$(cat m)"',
            'gh api graphql -f query="query { search(query: \\"cost \\$5\\") { a } }"')

    # An argument list or a substitution may hold a text option.
    # @scenario gh-post: A gh post in any other form is unreadable
    def test_an_argument_list_or_a_substitution_that_posts(self):
        self.assert_unreadable(
            'gh pr create "$@"',
            'gh pr create $ARGS',
            'gh pr create "${ARGS[@]}"',
            'gh issue create "${ARGS[@]}"',
            'gh pr new $FLAGS',
            'gh pr create --draft "${ARGS[@]}"',
            'gh pr comment "$@"',
            'gh pr edit 5 "${ARGS[@]}"',
            'gh pr comment 5 --body "$(cat c.md)"',
            'gh pr edit 5 --remove-milestone $EXTRA',
            'gh pr create "$(cat args)"')

    # A post verb given only a variable target sends nothing, and so does
    # gh text in a heredoc that no shell runs as commands.
    # @scenario gh-post: A command that sends no body is no post
    def test_variables_and_heredoc_text_that_send_nothing(self):
        self.assert_no_post(
            'cat > run.sh <<EOF\ncd $HOME\ngh pr comment 5 --body-file c.md\nEOF',
            'python3 - <<EOF\nprint("gh pr view 5 | gh pr comment 5 --body $x")\nEOF',
            'gh pr close $N',
            'gh pr edit $N --add-label x',
            'gh pr view "$@"',
            'gh pr list $ARGS')

    # A target may come after options; a line the splitter cannot read that
    # mentions no post passes.
    # @scenario gh-post: A command that sends no body is no post
    def test_targets_after_options_send_nothing(self):
        self.assert_no_post(
            'gh pr edit -R o/r "$N" --add-label bug',
            'gh pr close -R o/r "$N"',
            'gh issue reopen -R "$REPO" "$N"',
            'gh pr review --approve "$N"',
            'gh pr edit --add-label bug "$N"',
            'gh issue close --reason completed "$N"',
            'gh pr close -d "$N"',
            'echo "${x:-"<<EOF"}" "$(d)"\ngh pr view 1')

    # A function's body on a line the splitter reads is read. An argument
    # list, or a word that is not literal beyond the verb's target, may hold
    # a text option wherever it stands.
    # @scenario gh-post: A gh post in any other form is unreadable
    def test_a_function_or_a_stray_word_that_posts(self):
        self.assert_unreadable(
            'function f { gh pr comment 5 --body "$B"; }; f',
            'gh pr comment "${@}"', 'gh pr create --label "${@}"',
            'gh pr edit "$X" 5', 'gh pr edit $OPTS 123',
            'G=/x/github_app.py; "$G" gh pr comment 5 --body hi',
            '"$G" --identity b gh api -X POST repos/o/r/issues/5/comments -f body=x',
            'GH=/opt/homebrew/bin/gh; "$GH" pr comment 5 --body hi',
            'gh pr comment $(gh pr view --json number -q .number) --body hi',
            'gh pr create --base $(git branch --show-current) --title x --body-file c.md',
            'gh api repos/o/r/issues/$(cat n)/comments -f body=hi',
            'python3 /p/discord_bot.py --ident b edit --message-id 1 --message x; echo')
        self.assert_no_post('(cd x; ls) && echo "$(d)"; gh pr view 1',
                            '"$G" gh pr view 5', '"$GH" pr view 5',
                            'python3 "$SCRIPT" edit config.yaml && gh pr view 5',
                            'python3 "$X" gh pr list --search thread',
                            'gh pr view $(git branch --show-current) --comments',
                            'python3 /p/discord_bot.py read --channel post; echo')

    # A first word that is a variable may hold python; the words after it,
    # read as python's arguments, then post.
    # @scenario gh-post: A command run by a variable clearly posts as the command would
    def test_a_variable_holding_python_posts_as_python_would(self):
        self.assert_unreadable('"$PY" -I /abs/github_app.py gh pr comment 5 --body x',
                               '"$PY" -u /abs/github_app.py --identity b gh pr comment 5 --body x',
                               '"$PY" /abs/discord_bot.py post --message-file m.md',
                               '"$PY" -I /abs/discord_bot.py post --message-file m.md',
                               '"$PY" -m discord_bot post --message-file m.md')

    def test_a_substitution_is_shown_in_the_block(self):
        found = self.read('gh pr comment $(cat n) --body hi')
        assert isinstance(found, Unreadable)
        self.assertIn("`gh pr comment $(…) --body hi`", found.why)

    # A line the splitter cannot read is unreadable when it mentions a post
    # command, and passes when it mentions none.
    # @scenario gh-post: A form the reader can't split exactly is unreadable
    def test_a_line_the_splitter_cannot_read(self):
        self.assert_unreadable(
            "# it's\ngh pr comment 1 --body x",
            "PR_URL=`gh pr create --title t --body 'no footer'`",
            'url="$(gh pr create --title T --body "$(cat b)")"',
            'gh pr close 5 $X; echo "$(d)"',
            'url=`"/x/github_app.py" gh pr create --title t --body x`',
            'GH_TOKEN=$(cat ~/.tok) gh pr comment 5 --body "$(cat c.md)"',
            'GH_TOKEN="$(python3 /x/gh_token.py)"; gh pr comment 5 --body "$(cat c.md)"',
            'GH_REPO=o/r ; gh pr comment 5 --body "$(cat c.md)"',
            'TITLE="Don\'t merge" gh pr create --title "$TITLE" --body "$(cat c.md)"',
            'URL=$( gh pr create --title T --body "$(cat c.md)" )',
            'PR=$(gh pr create --head "$(git branch --show-current)" --body "$(cat c.md)")',
            'X=`gh pr comment 5 -R "o/r)" --body x`; echo "$(d)"',
            'python3 "$HOME/s/discord_bot.py" post --channel 1 --message "$(cat c.md)"',
            'python3 \'/x/discord_bot.py\' post --channel 1 --message "$(cat c.md)"',
            '"/x/github_app.py" gh pr comment 5 --body "$(cat c.md)"',
            'GH_TOKEN=x \\\n  gh pr comment 5 --body "$(cat c.md)"',
            'A=\'x y\' gh pr comment 5 --body "$(cat c.md)"',
            'G=~/x/github_app.py; python3 "$G" gh pr comment 5 --body "$(cat c.md)"',
            'gh pr comment 5 --body "$(cat c.md)"',
            'gh pr create --title t --body "$(cat <<\'EOF\'\nhi\nEOF\n)"',
            "# note it's\ngh pr comment 5 --body x",
            'url=$(gh pr create --title T --body "$(cat b)")',
            'GH_TOKEN="$(gh auth token)" gh pr create --title x --body-file b.md')
        self.assert_no_post(
            'v=$(gh pr view 5 --json url -q .url) "$(d)"',
            "gh pr view 5 --json body -q .body # it's",
            'gh pr merge 5 --body "$(cat c)"',
            'gh pr view 5 --jq "$(cat q)"')

    # A block names the command a pipe feeds.
    # @scenario gh-post: A gh post in any other form is unreadable
    def test_the_block_names_the_fed_command(self):
        found = self.read("echo x | python3 -m discord_bot post --channel 1 --message-file -")
        assert isinstance(found, Unreadable)
        self.assertIn("`python3 -m discord_bot post --channel 1 --message-file -` posts",
                      found.why)
        found = self.read("echo x | gh pr comment 5 -F -")
        assert isinstance(found, Unreadable)
        self.assertIn("`gh` posts", found.why)
