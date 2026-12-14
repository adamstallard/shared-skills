#!/usr/bin/env python3
"""Tests for gh_shell.py, the command reader prose's and spec-check's hooks
share. Its edge cases are tested through prose's posting hook
(.agents/skills/prose/scripts/test_hooks.py); these pin the interface both
hooks call.

    python3 test_gh_shell.py
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gh_shell  # noqa: E402
import handbacks  # noqa: E402


class CommandsTests(unittest.TestCase):
    def test_a_sequence_splits_into_simple_commands_with_text_and_source(self):
        commands, grouped = gh_shell._commands('cd /tmp && gh pr create --title "x y" -d')
        self.assertFalse(grouped)
        self.assertEqual([[text for text, _ in words] for words, _ in commands],
                         [["cd", "/tmp"], ["gh", "pr", "create", "--title", "x y", "-d"]])
        self.assertEqual(commands[1][0][4], ("x y", '"x y"'))

    def test_a_pipe_feeds_the_next_command(self):
        commands, _ = gh_shell._commands("gh pr view 5 | grep ready")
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

    def found(self, command):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}}
        return handbacks.handbacks_in(gh_shell, payload, "claude")[0]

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
                found, sole, reason = handbacks.handbacks_in(gh_shell, payload, "claude")
                self.assertEqual([(h.kind, h.selector) for h in found], [(kind, selector)])
                self.assertIs(sole, found[0], reason)
                self.assertTrue(found[0].what.startswith("github_app.py gh pr "))

    def test_only_a_variable_holding_the_script_s_path_names_it(self):
        for command in ("python3 $G gh pr ready 7",
                        "G=/s/other.py; python3 $G gh pr ready 7",
                        "G=/s/github_app.py; G=/s/other.py; python3 $G gh pr ready 7",
                        "G=/s/github_app.py$X; python3 $G gh pr ready 7",
                        "python3 /s/github_app.py gh pr ready 7 --undo",
                        "python3 /s/github_app.py check",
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
                self.assertEqual(self.found(command), [])

    def test_the_script_named_by_its_file_name_alone_is_read(self):
        self.assertEqual([h.kind for h in self.found("python3 github_app.py gh pr ready 7")],
                         ["ready"])

    def test_a_command_beside_gh_that_is_not_the_script_s_assignment_breaks_the_list(self):
        for command in ("X=1; gh pr ready 7", "time; gh pr ready 7"):
            with self.subTest(command=command):
                payload = {"tool_name": "Bash", "tool_input": {"command": command}}
                found, sole, _ = handbacks.handbacks_in(gh_shell, payload, "claude")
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
                self.assertEqual(handbacks.gh_alone(gh_shell, command), alone)
        self.assertFalse(handbacks.gh_alone(None, "gh pr ready"))

    def test_with_no_reader_a_command_holds_none(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "gh pr ready 7"}}
        self.assertEqual(handbacks.handbacks_in(None, payload, "claude")[0], [])

    def test_an_mcp_update_that_marks_ready_is_one(self):
        payload = {"tool_name": "mcp__github__update_pull_request",
                   "tool_input": {"owner": "o", "repo": "r", "pullNumber": 3, "draft": False}}
        found = handbacks.handbacks_in(gh_shell, payload, "claude")[0]
        self.assertEqual([(h.kind, h.selector, h.repo, h.named()) for h in found],
                         [("ready", "3", "o/r", True)])


class HandbackScenarioTests(unittest.TestCase):
    """gh-shell scenarios that spec-check's hook tests, in test_spec_check.py,
    don't tag, each checked by passing its command or payload straight to
    handbacks_in."""

    def read(self, command):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}}
        return handbacks.handbacks_in(gh_shell, payload, "claude")

    def judged(self, command):
        return self.read(command)[1] is not None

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
        def read(tool):
            payload = {"tool_name": tool, "tool_input": {"draft": False}}
            return handbacks.handbacks_in(gh_shell, payload, "claude")
        found, sole, _ = read("mcp__claude_ai_GitHub__update_pull_request")
        self.assertEqual(len(found), 1)
        self.assertIs(sole, found[0])
        self.assertEqual(read("mcp__other__github_update_pull_request")[0], [])

    # @scenario gh-shell: On Cursor, the server's own name tells a GitHub MCP tool
    def test_on_cursor_the_server_s_own_name_tells_a_github_mcp_tool(self):
        payload = {"tool_name": "update_pull_request", "tool_input": {"draft": False},
                   "mcp_server_name": "my-github"}
        found = handbacks.handbacks_in(gh_shell, payload, "cursor")[0]
        self.assertEqual([h.kind for h in found], ["ready"])

    # @scenario gh-shell: A gh call another program runs is not found
    def test_a_gh_call_another_program_runs_is_not_found(self):
        self.assertEqual(self.read("timeout 60 gh pr ready 7 -R o/r")[0], [])

    # @scenario gh-shell: A command the reader cannot split holds no hand-back
    def test_a_command_the_reader_cannot_split_holds_no_hand_back(self):
        self.assertEqual(self.read("gh pr ready 7 -R o/r # it's done")[0], [])

    # @scenario gh-shell: A gh call with a word that expands holds no hand-back
    def test_a_gh_call_with_a_word_that_expands_holds_no_hand_back(self):
        found, sole, reason = self.read('gh pr edit 7 -R o/r --add-reviewer "$WHO"')
        self.assertEqual((found, sole, reason), ([], None, None))

    # @scenario gh-shell: gh after a keyword is found
    def test_gh_after_a_keyword_is_found(self):
        found, sole, _ = self.read("time gh pr ready 7")
        self.assertEqual(len(found), 1)
        self.assertIs(sole, found[0])
        found, sole, _ = self.read("{ gh pr ready 7 -R o/r; }")
        self.assertEqual(len(found), 1)
        self.assertIsNone(sole)

    # @scenario gh-shell: A number or a URL names the pull request, a branch does not
    def test_a_number_or_a_url_names_the_pull_request_a_branch_does_not(self):
        for command, named in (("gh pr ready 12", True),
                               ("gh pr ready https://github.com/o/r/pull/12/files", True),
                               ("gh pr ready spec", False), ("gh pr ready '#12'", False)):
            with self.subTest(command=command):
                handback, = self.read(command)[0]
                self.assertEqual(handbacks.names_its_pr(handback), named)
                if named:
                    self.assertEqual(handbacks.number_of(handback.selector), "12")

    # @scenario gh-shell: GH_REPO names the repository and -R wins over it
    def test_gh_repo_names_the_repository_and_r_wins_over_it(self):
        for command, repo in (("GH_REPO=o/r gh pr ready 7", "o/r"),
                              ("GH_REPO=o/r gh pr ready 7 -R x/y", "x/y"),
                              ("gh pr ready 7", None)):
            with self.subTest(command=command):
                handback, = self.read(command)[0]
                self.assertEqual((handback.selector, handback.repo), ("7", repo))

    # @scenario gh-shell: A second gh call leaves a command unjudged
    def test_a_second_gh_call_leaves_a_command_unjudged(self):
        found, sole, _ = self.read("gh pr view 7 && gh pr ready 7")
        self.assertEqual([h.kind for h in found], ["ready"])
        self.assertIsNone(sole)

    # @scenario gh-shell: An escaped dollar and a ~user path expand, an escaped glob does not
    def test_an_escaped_dollar_and_a_user_path_expand_an_escaped_glob_does_not(self):
        self.assertFalse(self.judged('gh pr create -t "costs \\$5"'))
        self.assertFalse(self.judged("gh pr create --body-file ~root/pr.md"))
        self.assertTrue(self.judged("gh pr create -t costs\\*5"))

    # @scenario gh-shell: Only GH_REPO may be set, and only before gh
    def test_only_gh_repo_may_be_set_and_only_before_gh(self):
        for command in ("FOO=1 gh pr ready 7", "GH_REPO=o/r cd x && gh pr ready 7",
                        "X=1; gh pr ready 7", "printf -v x y && gh pr ready 7"):
            with self.subTest(command=command):
                self.assertFalse(self.judged(command))
        self.assertTrue(self.judged("GH_REPO=o/r gh pr ready 7"))

    # @scenario gh-shell: A printf that builds a URL from its arguments is judged
    def test_a_printf_that_builds_a_url_from_its_arguments_is_judged(self):
        self.assertTrue(self.judged('printf "%s/pull/%s" https://github.com/o/r 13 && '
                                    "gh pr ready 7"))

    # @scenario gh-shell: git push takes only the listed options
    def test_git_push_takes_only_the_listed_options(self):
        self.assertTrue(self.judged("git push -u origin HEAD && gh pr create -t x"))
        self.assertFalse(self.judged("git push --dry-run && gh pr create -t x"))

    # @scenario gh-shell: git commit takes only the listed options
    def test_git_commit_takes_only_the_listed_options(self):
        self.assertTrue(self.judged("git commit -am msg && gh pr create -t x"))
        self.assertFalse(self.judged("git commit -v -m x && gh pr create -t x"))
        self.assertFalse(self.judged("git commit -- f && gh pr create -t x"))

    # @scenario gh-shell: A gh call another program runs gets a reason
    def test_a_gh_call_another_program_runs_gets_a_reason(self):
        found, _, reason = self.read("timeout 60 gh pr ready 12")
        self.assertEqual(found, [])
        self.assertIsNotNone(reason)
        self.assertIn("`timeout`", reason[0])
        self.assertIsNone(self.read("timeout 60 gh pr view 12")[2])

    # @scenario gh-shell: A gh call inside a shell's -c word gets a reason
    def test_a_gh_call_inside_a_shell_s_c_word_gets_a_reason(self):
        for command in ("bash -c 'gh pr ready 7'", "bash -c \"sh -c 'gh pr ready 7'\""):
            with self.subTest(command=command):
                found, _, reason = self.read(command)
                self.assertEqual(found, [])
                self.assertIsNotNone(reason)

    # @scenario gh-shell: A gh call with a word that expands gets a reason
    def test_a_gh_call_with_a_word_that_expands_gets_a_reason(self):
        found, _, reason = self.read('gh pr ready 7 -R "$REPO"')
        self.assertEqual(found, [])
        self.assertIsNotNone(reason)
        self.assertIn('"$REPO"', reason[0])


if __name__ == "__main__":
    unittest.main()
