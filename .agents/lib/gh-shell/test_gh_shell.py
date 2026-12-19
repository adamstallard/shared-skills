#!/usr/bin/env python3
# These tests check gh_shell's private functions too.
# pyright: reportPrivateUsage=false
"""Tests for gh_shell.py, the command reader prose's and spec-check's hooks
share. Its edge cases are tested through prose's posting hook
(.agents/skills/prose/scripts/test_hooks.py); these pin the interface both
hooks call.

    python3 test_gh_shell.py
"""

import pathlib
import sys
import unittest
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gh_shell  # noqa: E402
import handbacks  # noqa: E402

READER: handbacks.Reader = gh_shell


def split(command: str) -> tuple[list[tuple[list[tuple[str, str]], bool]], bool]:
    """gh_shell._commands for a command it reads."""
    read = gh_shell._commands(command)
    assert read is not None
    return read


class CommandsTests(unittest.TestCase):
    def test_a_sequence_splits_into_simple_commands_with_text_and_source(self):
        commands, grouped = split('cd /tmp && gh pr create --title "x y" -d')
        self.assertFalse(grouped)
        self.assertEqual([[text for text, _ in words] for words, _ in commands],
                         [["cd", "/tmp"], ["gh", "pr", "create", "--title", "x y", "-d"]])
        self.assertEqual(commands[1][0][4], ("x y", '"x y"'))

    def test_a_pipe_feeds_the_next_command(self):
        commands, _ = split("gh pr view 5 | grep ready")
        self.assertEqual([fed for _, fed in commands], [False, True])

    def test_a_command_substitution_is_not_read(self):
        self.assertIsNone(gh_shell._commands('gh pr ready "$(git branch --show-current)"'))


class WordsTests(unittest.TestCase):
    def test_plain_words_keep_whether_they_were_quoted(self):
        self.assertEqual(gh_shell._words("gh pr edit -b 'a b'"),
                         [("gh", False), ("pr", False), ("edit", False), ("-b", False),
                          ("a b", True)])

    def test_an_expansion_is_not_a_plain_word(self):
        self.assertIsNone(gh_shell._words('gh pr create --body "$BODY"'))
        self.assertIsNone(gh_shell._words("cd ~/x"))


class GhArgsTests(unittest.TestCase):
    def test_a_leading_repo_flag_is_dropped(self):
        words = gh_shell._words("gh -R o/r pr ready 5")
        assert words is not None
        self.assertEqual([text for text, _ in gh_shell._gh_args(words)], ["pr", "ready", "5"])


class TablesTests(unittest.TestCase):
    def test_the_flag_tables_name_the_flags_both_hooks_read(self):
        self.assertIn("reviewer", gh_shell.LONG_FLAGS["pr"]["create"][0])
        self.assertIn("draft", gh_shell.LONG_FLAGS["pr"]["create"][1])
        self.assertIn("add-reviewer", gh_shell.LONG_FLAGS["pr"]["edit"][0])
        self.assertIn("r", gh_shell.SHORT_VALUES["pr"]["create"])
        self.assertTrue(gh_shell.GITHUB_MCP.match("mcp__plugin_x_github__create_pull_request"))

    # gh_shell's and handbacks.py's GITHUB_MCP match a tool whose server
    # name holds github, ignoring case, and no other.
    def test_a_github_mcp_tool_is_named_by_its_server(self):
        for tool in ("mcp__github__x", "mcp__GitHub__x", "mcp__claude_ai_GitHub__x",
                     "mcp__my-github-server__x"):
            with self.subTest(tool=tool):
                self.assertTrue(gh_shell.GITHUB_MCP.match(tool))
                self.assertTrue(handbacks.GITHUB_MCP.match(tool))
        for tool in ("mcp__other__github_x", "mcp__linear__x", "github__x"):
            with self.subTest(tool=tool):
                self.assertFalse(gh_shell.GITHUB_MCP.match(tool))
                self.assertFalse(handbacks.GITHUB_MCP.match(tool))


class HandbacksTests(unittest.TestCase):
    """handbacks.py, which spec-check's hand-back hook and prose's posting
    hook share; its edge cases are tested through spec-check's hook."""

    def found(self, command: str) -> list[handbacks.Handback]:
        payload: dict[str, Any] = {"tool_name": "Bash", "tool_input": {"command": command}}
        return handbacks.handbacks_in(READER, payload, "claude")[0]

    def test_each_kind_of_hand_back_is_found(self):
        for command, kind in (("gh pr create -t x -b y", "create"), ("gh pr ready 7", "ready"),
                              ("gh pr edit 7 --add-reviewer adam", "review")):
            with self.subTest(command=command):
                self.assertEqual([h.kind for h in self.found(command)], [kind])

    def test_a_draft_an_undo_or_a_plain_edit_is_not_one(self):
        for command in ("gh pr create --draft -t x -b y", "gh pr ready 7 --undo",
                        "gh pr edit 7 --body x", "gh pr view 7"):
            with self.subTest(command=command):
                self.assertEqual(self.found(command), [])

    def test_gh_through_github_app_s_script_is_read_as_that_gh(self):
        app = "/s/github-app/scripts/github_app.py"
        for command, kind, selector in (
                (f"python3 {app} gh pr ready 7", "ready", "7"),
                (f"G={app}; python3 $G gh pr ready 7", "ready", "7"),
                (f"G='{app}' && python3 \"$G\" --identity bot gh -- pr edit 7 --add-reviewer a",
                 "review", "7"),
                (f"G={app}\npython3 ${{G}} --identity=bot run -- gh pr create -t x -b y",
                 "create", None)):
            with self.subTest(command=command):
                payload = {"tool_name": "Bash", "tool_input": {"command": command}}
                found, sole, reason = handbacks.handbacks_in(READER, payload, "claude")
                self.assertEqual([(h.kind, h.selector) for h in found], [(kind, selector)])
                self.assertIs(sole, found[0], reason)
                self.assertTrue(found[0].what.startswith("github_app.py gh pr "))

    def test_only_a_variable_holding_the_script_s_path_names_it(self):
        # Each gh word is still found, but as a gh call python3 runs, so
        # python3 stands before it and the command is not judged.
        for command in ("python3 $G gh pr ready 7",
                        "G=/s/other.py; python3 $G gh pr ready 7",
                        "G=/s/github_app.py; G=/s/other.py; python3 $G gh pr ready 7",
                        "G=/s/github_app.py$X; python3 $G gh pr ready 7",
                        "python3 /s/foo_github_app.py gh pr ready 7",
                        "G=/s/github_app.py true; python3 $G gh pr ready 7",
                        "G=/s/github_app.py; unset G; python3 $G gh pr ready 7",
                        "G=/s/github_app.py; export G=/s/other.py; python3 $G gh pr ready 7",
                        "G=/s/github_app.py; G+=x; python3 $G gh pr ready 7",
                        "G=/s/github_app.py; G[0]=x; python3 $G gh pr ready 7",
                        "G=/s/github_app.py; source f; python3 $G gh pr ready 7",
                        "G=/s/github_app.py; for G in /s/o.py; do python3 $G gh pr ready 7; done",
                        # run executes its first word, GH_REPO=o/r, as the
                        # program, so gh never runs.
                        "python3 /s/github_app.py run -- GH_REPO=o/r gh pr ready 5"):
            with self.subTest(command=command):
                payload = {"tool_name": "Bash", "tool_input": {"command": command}}
                found, sole, reason = handbacks.handbacks_in(READER, payload, "claude")
                self.assertEqual([h.what for h in found], ["gh pr ready"])
                self.assertIsNone(sole)
                self.assertIsNotNone(reason)
        for command in ("python3 /s/github_app.py gh pr ready 7 --undo",
                        "python3 /s/github_app.py check"):
            with self.subTest(command=command):
                self.assertEqual(self.found(command), [])

    def test_the_script_named_by_its_file_name_alone_is_read(self):
        self.assertEqual([h.kind for h in self.found("python3 github_app.py gh pr ready 7")],
                         ["ready"])

    def test_a_command_beside_gh_that_is_not_the_script_s_assignment_breaks_the_list(self):
        for command in ("X=1; gh pr ready 7", "sleep; echo; gh pr ready 7"):
            with self.subTest(command=command):
                payload = {"tool_name": "Bash", "tool_input": {"command": command}}
                found, sole, _ = handbacks.handbacks_in(READER, payload, "claude")
                self.assertEqual(len(found), 1)
                self.assertIsNone(sole)

    def test_gh_alone_takes_the_script_s_form_too(self):
        for command, alone in (("gh pr ready", True), ("cd x && gh pr ready", False),
                               ("python3 /s/github_app.py gh pr ready", True),
                               ("G=/s/github_app.py; python3 $G gh pr ready", True),
                               ("G=/s/github_app.py; cd x; python3 $G gh pr ready", False),
                               ("python3 /s/github_app.py run -- git push", False),
                               ("G=/s/github_app.py; python3 $G gh pr ready $B", False),
                               ("G=/s/github_app.py; python3 $G gh pr ready; cd x", False),
                               ("X=1; python3 /s/github_app.py gh pr ready", False),
                               ("python3 /s/github_app.py --identity bot", False),
                               (None, False)):
            with self.subTest(command=command):
                self.assertEqual(handbacks.gh_alone(READER, command), alone)
        self.assertFalse(handbacks.gh_alone(None, "gh pr ready"))

    def test_with_no_reader_a_command_holds_none(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "gh pr ready 7"}}
        self.assertEqual(handbacks.handbacks_in(None, payload, "claude")[0], [])

    def test_an_mcp_update_that_marks_ready_is_one(self):
        payload = {"tool_name": "mcp__github__update_pull_request",
                   "tool_input": {"owner": "o", "repo": "r", "pullNumber": 3, "draft": False}}
        found = handbacks.handbacks_in(READER, payload, "claude")[0]
        self.assertEqual([(h.kind, h.selector, h.repo, h.named()) for h in found],
                         [("ready", "3", "o/r", True)])


class HandbackScenarioTests(unittest.TestCase):
    """gh-shell scenarios that spec-check's hook tests, in test_spec_check.py,
    don't tag, each checked by passing its command or payload straight to
    handbacks_in."""

    def read(self, command: str) -> tuple[list[handbacks.Handback], handbacks.Handback | None,
                                          str | None]:
        payload = {"tool_name": "Bash", "tool_input": {"command": command}}
        return handbacks.handbacks_in(READER, payload, "claude")

    def judged(self, command: str) -> bool:
        return self.read(command)[1] is not None

    def named(self, command: str) -> list[tuple[str | None, str | None]]:
        return [(h.selector, h.repo) for h in self.read(command)[0]]

    # @scenario gh-shell: A switch set to false is off
    def test_a_switch_set_to_false_is_off(self):
        self.assertEqual([h.kind for h in self.read("gh pr create --draft=false -t x")[0]],
                         ["create"])

    # @scenario gh-shell: An undone ready and a plain edit are no hand-backs
    def test_an_undone_ready_and_a_plain_edit_are_no_hand_backs(self):
        for command in ("gh pr ready 7 --undo", "gh pr edit 7 --body x"):
            with self.subTest(command=command):
                self.assertEqual(self.read(command)[0], [])

    # @scenario gh-shell: A tool of a server named for GitHub is a GitHub MCP tool
    def test_a_tool_of_a_server_named_for_github_is_a_github_mcp_tool(self):
        def read(tool: str) -> tuple[list[handbacks.Handback], handbacks.Handback | None,
                                     str | None]:
            payload = {"tool_name": tool, "tool_input": {"draft": False}}
            return handbacks.handbacks_in(READER, payload, "claude")
        found, sole, _ = read("mcp__claude_ai_GitHub__update_pull_request")
        self.assertEqual(len(found), 1)
        self.assertIs(sole, found[0])
        self.assertEqual(read("mcp__other__github_update_pull_request")[0], [])

    # @scenario gh-shell: On Cursor, the server's own name tells a GitHub MCP tool
    def test_on_cursor_the_server_s_own_name_tells_a_github_mcp_tool(self):
        payload = {"tool_name": "update_pull_request", "tool_input": {"draft": False},
                   "mcp_server_name": "my-github"}
        found = handbacks.handbacks_in(READER, payload, "cursor")[0]
        self.assertEqual([h.kind for h in found], ["ready"])

    # @scenario gh-shell: A gh call only passed as an argument is found
    def test_a_gh_call_only_passed_as_an_argument_is_found(self):
        self.assertEqual(self.named("echo gh pr ready 7 -R o/r"), [("7", "o/r")])

    # @scenario gh-shell: A gh call by path or two -c words deep is found, three deep is not
    def test_a_gh_call_by_path_or_two_c_words_deep_is_found_three_deep_is_not(self):
        self.assertEqual(self.named("/usr/bin/gh pr ready 7"), [("7", None)])
        self.assertEqual(self.named("""sh -c "bash -c 'gh pr ready 7'" """), [("7", None)])
        self.assertEqual(self.read("""sh -c "sh -c \\"sh -c 'gh pr ready 7'\\"" """)[0], [])

    # @scenario gh-shell: A heredoc's text in a commit message holds no hand-back
    def test_a_heredoc_s_text_in_a_commit_message_holds_no_hand_back(self):
        command = ("git commit -m \"$(cat <<'EOF'\n"
                   "Teach the reader's \"gh pr ready\" check\nEOF\n)\"")
        self.assertEqual(self.read(command), ([], None, None))

    # @scenario gh-shell: A word that expands is unknown, not empty
    def test_a_word_that_expands_is_unknown_not_empty(self):
        found = self.read('gh pr edit 7 -R o/r --add-reviewer "$WHO"')[0]
        self.assertEqual([(h.selector, h.repo, h.reviewers) for h in found], [("7", "o/r", [])])
        self.assertEqual(self.named('gh pr edit 7 --add-reviewer="$WHO"'), [("7", None)])
        self.assertEqual(self.named('gh pr ready "$N" -R o/r'), [(None, "o/r")])
        for command in ('gh pr "$V" 7', "gh pr create --draft $R", 'gh pr create --draft="$D"',
                        "gh pr ready 7 --undo $U", "gh pr create --dry-run $X",
                        'gh pr edit 7 --body x "$X"'):
            with self.subTest(command=command):
                found, sole, reason = self.read(command)
                self.assertEqual(len(found), 1)
                self.assertIsNone(sole)
                self.assertIsNotNone(reason)

    def test_an_unknown_value_a_flag_takes_makes_no_hand_back(self):
        for command in ('gh pr create --draft -t "$T"', 'gh pr edit 7 --body "$B"',
                        'gh pr view "$N"', 'grep gh "$F"'):
            with self.subTest(command=command):
                self.assertEqual(self.read(command), ([], None, None))

    # A judged command is one whose output spec-check's hook trusts.
    # @scenario gh-shell: Output sent elsewhere leaves a command unjudged
    def test_output_sent_elsewhere_leaves_a_command_unjudged(self):
        self.assertTrue(self.judged("gh pr ready 7 2>&1"))
        for command in ("gh pr create -t x > out", "gh pr ready 7 2>/dev/null"):
            with self.subTest(command=command):
                self.assertFalse(self.judged(command))

    def test_only_joining_outputs_or_reading_input_keeps_a_command_judged(self):
        for command in ("gh pr ready 7 >&2", "gh pr ready 7 1>&2", "gh pr create -t x <<<y",
                        "gh pr create -F - <<EOF\nbody\nEOF"):
            with self.subTest(command=command):
                self.assertTrue(self.judged(command))
        for command in ("gh pr ready 7 >&-", "gh pr ready 7 &>log", "gh pr ready 7 >>log",
                        "gh pr ready 7 2>&1 >log", "gh pr ready 7 1<f", "gh pr ready 7 >&3",
                        "git push 2>/dev/null && gh pr ready 7"):
            with self.subTest(command=command):
                found, sole, reason = self.read(command)
                self.assertEqual(len(found), 1)
                self.assertIsNone(sole)
                self.assertIn("sends output where the hook cannot read it", reason or "")

    # @scenario gh-shell: A line the reader cannot split is split plainly
    def test_a_line_the_reader_cannot_split_is_split_plainly(self):
        for command in ("gh pr ready 7 -R o/r # it's done",
                        'gh pr ready 7 -R o/r && echo "$(date)"',
                        "echo `gh pr ready 7 -R o/r`"):
            with self.subTest(command=command):
                self.assertIsNone(READER._commands(command))  # pyright: ignore[reportPrivateUsage]
                self.assertEqual(self.named(command), [("7", "o/r")])
                self.assertIsNone(self.read(command)[1])

    # @scenario gh-shell: A hand-back beside a quote that does not close names nothing
    def test_a_hand_back_beside_a_quote_that_does_not_close_names_nothing(self):
        found, sole, reason = self.read("gh pr ready 7 -R o/r; echo it's")
        self.assertEqual([(h.kind, h.selector, h.repo) for h in found], [("ready", None, None)])
        self.assertIsNone(sole)
        self.assertIsNotNone(reason)

    # @scenario gh-shell: gh after a keyword is found
    def test_gh_after_a_keyword_is_found(self):
        for command in ("time gh pr ready 7", "{ gh pr ready 7 -R o/r; }",
                        "if gh pr ready 7; then true; fi"):
            with self.subTest(command=command):
                found, sole, reason = self.read(command)
                self.assertEqual(len(found), 1)
                self.assertIs(sole, found[0], reason)

    # @scenario gh-shell: A number or a URL names the pull request, a branch does not
    def test_a_number_or_a_url_names_the_pull_request_a_branch_does_not(self):
        for command, named in (("gh pr ready 12", True), ("gh pr ready '#12'", True),
                               ("gh pr ready https://github.com/o/r/pull/12/files", True),
                               ("gh pr ready spec", False)):
            with self.subTest(command=command):
                handback, = self.read(command)[0]
                self.assertEqual(handbacks.names_its_pr(handback), named)
                if named:
                    assert handback.selector is not None
                    self.assertEqual(handbacks.number_of(handback.selector), "12")

    # @scenario gh-shell: GH_REPO names the repository and -R wins over it
    def test_gh_repo_names_the_repository_and_r_wins_over_it(self):
        for command, repo in (("GH_REPO=o/r gh pr ready 7", "o/r"),
                              ("GH_REPO=o/r gh pr ready 7 -R x/y", "x/y"),
                              ("gh pr ready 7", None)):
            with self.subTest(command=command):
                self.assertEqual(self.named(command), [("7", repo)])

    # @scenario gh-shell: A second gh call leaves a command unjudged
    def test_a_second_gh_call_leaves_a_command_unjudged(self):
        found, sole, _ = self.read("gh pr view 7 && gh pr ready 7")
        self.assertEqual([h.kind for h in found], ["ready"])
        self.assertIsNone(sole)

    # @scenario gh-shell: A word that is not literal leaves a command unjudged
    def test_a_word_that_is_not_literal_leaves_a_command_unjudged(self):
        self.assertFalse(self.judged("cd ~/x && gh pr ready 7"))
        self.assertFalse(self.judged("gh pr create -t costs\\*5"))
        self.assertTrue(self.judged("gh pr create -t 'costs $5'"))

    # @scenario gh-shell: Only GH_REPO may be set, and only before gh
    def test_only_gh_repo_may_be_set_and_only_before_gh(self):
        for command in ("FOO=1 gh pr ready 7", "GH_REPO=o/r cd x && gh pr ready 7",
                        "X=1; gh pr ready 7"):
            with self.subTest(command=command):
                self.assertFalse(self.judged(command))
        self.assertTrue(self.judged("GH_REPO=o/r gh pr ready 7"))

    # @scenario gh-shell: Only the listed commands stand beside a hand-back
    def test_only_the_short_list_stands_beside_a_hand_back(self):
        self.assertTrue(self.judged("git push -u origin HEAD && gh pr ready 7"))
        for command in ("echo done && gh pr ready 7", "git log && gh pr create --fill",
                        "printf 'https://github.com/o/r/pull/7' && gh pr ready 7"):
            with self.subTest(command=command):
                self.assertFalse(self.judged(command))

    # @scenario gh-shell: git push takes only the listed options
    def test_git_push_takes_only_the_listed_options(self):
        self.assertTrue(self.judged("git push -u origin HEAD && gh pr create -t x"))
        self.assertFalse(self.judged("git push --dry-run && gh pr create -t x"))

    # @scenario gh-shell: git commit takes only the listed options
    def test_git_commit_takes_only_the_listed_options(self):
        self.assertTrue(self.judged("git commit -am msg -- f && gh pr create -t x"))
        self.assertFalse(self.judged("git commit -v -m x && gh pr create -t x"))

    # @scenario gh-shell: A gh call another program runs gets a reason
    def test_a_gh_call_another_program_runs_gets_a_reason(self):
        found, sole, reason = self.read("timeout 60 gh pr ready 12 -R o/r")
        self.assertEqual([(h.selector, h.repo) for h in found], [("12", "o/r")])
        self.assertIsNone(sole)
        self.assertIn("`timeout`", reason or "")
        self.assertIsNone(self.read("timeout 60 gh pr view 12")[2])

    # @scenario gh-shell: A gh call inside a shell's -c word gets a reason
    def test_a_gh_call_inside_a_shell_s_c_word_gets_a_reason(self):
        for command in ("bash -c 'gh pr ready 7'", "bash -c \"sh -c 'gh pr ready 7'\""):
            with self.subTest(command=command):
                found, sole, reason = self.read(command)
                self.assertEqual([h.kind for h in found], ["ready"])
                self.assertIsNone(sole)
                self.assertIsNotNone(reason)

    # @scenario gh-shell: A gh call with a word that expands gets a reason
    def test_a_gh_call_with_a_word_that_expands_gets_a_reason(self):
        found, _, reason = self.read('gh pr ready 7 -R "$REPO"')
        self.assertEqual([(h.selector, h.repo) for h in found], [("7", None)])
        self.assertIn('"$REPO"', reason or "")

    # @scenario gh-shell: A closing keyword is never named as a program
    def test_a_closing_keyword_is_never_named_as_a_program(self):
        reason = self.read("if gh pr ready 7; then echo ok; fi")[2] or ""
        self.assertIn("`echo ok`", reason)
        self.assertNotIn("fi", reason.replace("`echo ok`", ""))


class FoundByBugHunterHandbackRun8Tests(unittest.TestCase):
    """Bug-hunter's run over the code that finds every gh call: read_line,
    read_simple and substitutions."""

    def read(self, command: str) -> tuple[list[handbacks.Handback], handbacks.Handback | None,
                                          str | None]:
        payload = {"tool_name": "Bash", "tool_input": {"command": command}}
        return handbacks.handbacks_in(READER, payload, "claude")

    def test_a_c_in_a_cluster_of_a_shell_s_options_is_read(self):
        for command in ("bash -lc 'gh pr ready 12 -R o/r'", "zsh -ec 'gh pr ready 12 -R o/r'",
                        "sh -c -- 'gh pr ready 12 -R o/r'"):
            with self.subTest(command=command):
                found, sole, reason = self.read(command)
                self.assertEqual([h.selector for h in found], ["12"])
                self.assertIsNone(sole)
                self.assertIsNotNone(reason)

    def test_a_parenthesis_in_a_quoted_heredoc_does_not_end_its_substitution(self):
        command = ('git commit -m "$(cat <<\'EOF\'\n'
                   "docs: say (a) and b) `gh pr ready 7` is a hand-back\n"
                   'EOF\n)"')
        self.assertEqual(self.read(command), ([], None, None))

    def test_a_long_commit_message_with_a_stray_parenthesis_holds_no_hand_back(self):
        pairs = " ".join(f"({n})" for n in range(60))
        command = ('git commit -m "$(cat <<\'EOF\'\n'
                   f"Fix 1) {pairs}\nthen `gh pr ready 7`\nEOF\n)\"")
        self.assertEqual(self.read(command), ([], None, None))

    def test_a_long_pull_request_body_with_a_stray_parenthesis_holds_no_hand_back(self):
        links = "\n".join(f"- [spec {k}](specs/{k}.md) (see #{k})" for k in range(100))
        command = ('gh pr edit 7 --body "$(cat <<\'EOF\'\n'
                   f"1) a commit message\nNeither runs `gh pr ready 7` any more.\n{links}\nEOF\n)\"")
        self.assertEqual(self.read(command)[0], [])

    def test_a_quote_in_a_heredoc_s_text_does_not_open_a_quote(self):
        command = ('git commit -m "$(cat <<\'EOF\'\nspec-check: treat "the PR\'s draft" as read\n\n'
                   'The hook now lets gh pr ready 7 through.\nEOF\n)"')
        self.assertEqual(self.read(command), ([], None, None))

    def test_the_last_repository_flag_written_names_the_repository(self):
        for command, repo in (("gh pr edit 7 --add-reviewer x -R o/r --repo=p/q", "p/q"),
                              ("gh pr edit 7 --add-reviewer x --repo=p/q -R o/r", "o/r")):
            with self.subTest(command=command):
                self.assertEqual([h.repo for h in self.read(command)[0]], [repo])

    def test_a_backslash_at_the_end_of_a_line_split_plainly_is_kept(self):
        for command in ('gh pr ready 7 && echo "$(date)" \\', "gh pr ready 7; sh -c foo\\ # it's"):
            with self.subTest(command=command):
                self.assertEqual([h.kind for h in self.read(command)[0]], ["ready"])

    def test_a_line_continuation_on_a_line_split_plainly_joins_the_words(self):
        found, _, reason = self.read("gh pr ready \\\n7 -R o/r # it's done")
        self.assertEqual([(h.selector, h.repo) for h in found], [("7", "o/r")])
        self.assertIsNotNone(reason)

    def test_an_escaped_blank_in_a_c_word_is_read_as_a_blank(self):
        found = self.read("sh -c gh\\ pr\\ ready\\ 7")[0]
        self.assertEqual([h.selector for h in found], ["7"])

    def test_a_substitution_on_a_line_whose_quote_does_not_close_names_nothing(self):
        found = self.read("echo `gh pr ready 7 -R o/r`; echo it's")[0]
        self.assertEqual([(h.selector, h.repo) for h in found], [(None, None)])

    def test_a_repository_flag_with_no_value_holds_no_hand_back(self):
        for command in ("gh -R; gh pr ready 7", "gh pr -R; gh pr ready 7"):
            with self.subTest(command=command):
                self.assertEqual([h.selector for h in self.read(command)[0]], ["7"])

    def test_each_backtick_substitution_is_read_once(self):
        found = self.read("echo `true` gh pr ready 7 `true` # it's")[0]
        self.assertEqual([h.selector for h in found], ["7"])


class FoundByBugHunterHandbackRun9Tests(unittest.TestCase):
    """Bug-hunter's run over unknown words, hidden output, substitution_end
    and masked."""

    def read(self, command: str) -> tuple[list[handbacks.Handback], handbacks.Handback | None,
                                          str | None]:
        payload = {"tool_name": "Bash", "tool_input": {"command": command}}
        return handbacks.handbacks_in(READER, payload, "claude")

    def test_an_unquoted_flag_value_that_may_vanish_makes_a_hand_back(self):
        for command in ("gh pr create --title $TITLE --body-file b --draft",
                        "gh pr create -t $T --draft --body-file b",
                        "gh pr create -t$T --draft --body-file b",
                        "gh pr create -t `cat t` --draft --body-file b",
                        "gh pr create --body $B --dry-run -t x"):
            with self.subTest(command=command):
                found, sole, reason = self.read(command)
                self.assertEqual([h.kind for h in found], ["create"])
                self.assertIsNone(sole)
                self.assertIsNotNone(reason)

    def test_a_quoted_flag_value_cannot_vanish(self):
        self.assertEqual(self.read('gh pr create -t "$T" --draft --body-file b'),
                         ([], None, None))

    def test_a_quoted_parenthesis_does_not_end_a_substitution_late(self):
        self.assertEqual(self.read("git commit -m \"$(echo 'Teach gh pr ready (draft')\""),
                         ([], None, None))
        found = self.read("git commit -m \"$(echo 'fix (x')\" && gh pr ready 7 -R o/r")[0]
        self.assertEqual([(h.selector, h.repo) for h in found], [("7", "o/r")])

    def test_a_repeated_switch_takes_its_last_value(self):
        self.assertEqual(self.read("gh pr create --draft=false --draft -t x"), ([], None, None))
        self.assertEqual([h.kind for h in self.read("gh pr create --draft --draft=false -t x")[0]],
                         ["create"])

    def test_a_switch_set_to_f_is_off(self):
        self.assertEqual([h.kind for h in self.read("gh pr create --draft=f -t x")[0]], ["create"])

    def test_an_unknown_rest_of_a_short_cluster_may_be_a_flag(self):
        found, sole, reason = self.read('gh pr create -d"$X" -t x')
        self.assertEqual([h.kind for h in found], ["create"])
        self.assertIsNone(sole)
        self.assertIsNotNone(reason)

    def test_a_read_write_redirection_of_input_hides_no_output(self):
        self.assertIsNotNone(self.read("gh pr ready 7 <>f")[1])

    def test_a_descriptor_belongs_to_its_own_redirection_only(self):
        self.assertIsNotNone(self.read("gh pr ready 7 2>&1 <f")[1])
        self.assertIsNone(self.read("gh pr ready 7 2<f")[1])

    def test_an_apostrophe_in_a_heredoc_does_not_hide_its_substitution_s_end(self):
        message = "git commit -m \"$(cat <<'EOF'\ndon't (x) teach gh pr ready\nEOF\n)\""
        self.assertEqual(self.read(message), ([], None, None))
        found = self.read(message + " && gh pr ready 7 -R o/r")[0]
        self.assertEqual([(h.selector, h.repo) for h in found], [("7", "o/r")])

    def test_a_backslash_escapes_only_outside_single_quotes_when_a_word_may_split(self):
        for command in ("gh pr create -t 'a\\'$T --draft", 'gh pr create -t "\\""$T --draft'):
            with self.subTest(command=command):
                self.assertEqual([h.kind for h in self.read(command)[0]], ["create"])
        self.assertEqual(self.read("gh pr create --draft -t \\$x"), ([], None, None))

    def test_an_escaped_or_quoted_parenthesis_does_not_end_a_substitution(self):
        for command in ('X="$(echo \\); gh pr ready 7)"',
                        'X="$(echo "$(echo "x)")"; gh pr ready 7)"'):
            with self.subTest(command=command):
                self.assertEqual([h.selector for h in self.read(command)[0]], ["7"])

    def test_a_switch_given_by_both_its_names_may_be_off(self):
        found = self.read("gh pr create -d --draft=false -t x")[0]
        self.assertEqual([h.kind for h in found], ["create"])

    def test_an_empty_reviewer_keeps_the_reviewers_given_before_it(self):
        for command in ('gh pr create --draft --reviewer a --reviewer ""',
                        'gh pr create --draft --reviewer a -r ""',
                        'gh pr edit 7 --add-reviewer a --add-reviewer ""'):
            with self.subTest(command=command):
                self.assertEqual([h.reviewers for h in self.read(command)[0]], [["a"]])

    def test_an_apostrophe_in_a_comment_does_not_end_a_substitution_early(self):
        for command in ("X=\"$(\n# it's\necho ')'; gh pr ready 7\n)\"",
                        "X=\"$(# it's\n$(echo ')'); gh pr ready 7)\""):
            with self.subTest(command=command):
                self.assertEqual([h.selector for h in self.read(command)[0]], ["7"])


if __name__ == "__main__":
    unittest.main()
