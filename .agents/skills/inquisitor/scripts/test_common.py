"""Tests for common.py: the paths it builds, how the script tells an
Igor's run by IGOR_RUN, and the errors and output every command shares."""

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import common
import config


def env(**values: str) -> Any:
    """A patch of os.environ that adds these values and removes every
    variable whose name starts with IGOR_RUN, and XDG_CONFIG_HOME and
    XDG_STATE_HOME, unless given."""
    clean = {k: v for k, v in os.environ.items()
             if not k.startswith("IGOR_RUN") and k not in ("XDG_CONFIG_HOME", "XDG_STATE_HOME")}
    clean.update(values)
    return mock.patch.dict(os.environ, clean, clear=True)


class ConfigPath(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.home = self.root / "home"

    def write_login(self, base: Path, login: str) -> None:
        path = base / "shared-skills" / "inquisitor.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"login": login}))

    def test_xdg_config_home_places_the_configuration(self) -> None:
        # @scenario inquisitor: XDG_CONFIG_HOME places the configuration
        # The script's half: it reads the file under XDG_CONFIG_HOME, not the
        # one under HOME. Setup's save is test_setup's.
        x = self.root / "x"
        self.write_login(x, "alice")
        self.write_login(self.home / ".config", "bob")
        with env(HOME=str(self.home), XDG_CONFIG_HOME=str(x)):
            self.assertEqual(common.config_path(), x / "shared-skills" / "inquisitor.json")
            self.assertEqual(config.load().login, "alice")

    def test_without_xdg_config_home_the_configuration_is_under_home(self) -> None:
        # @scenario inquisitor: Without XDG_CONFIG_HOME the configuration is under HOME
        self.write_login(self.home / ".config", "alice")
        for extra in ({}, {"XDG_CONFIG_HOME": ""}):
            with self.subTest(extra=extra), env(HOME=str(self.home), **extra):
                self.assertEqual(common.config_path(),
                                 self.home / ".config" / "shared-skills" / "inquisitor.json")
                self.assertEqual(config.load().login, "alice")


class StatePaths(unittest.TestCase):
    def test_the_state_folders_follow_xdg_state_home(self) -> None:
        # @scenario answer-service: The state folder follows XDG_STATE_HOME
        # Set, it holds the state; unset or empty, HOME/.local/state does.
        with env(HOME="/h", XDG_STATE_HOME="/x/state"):
            self.assertEqual(common.state_home(), Path("/x/state"))
            self.assertEqual(common.verdicts_dir(), Path("/x/state/inquisitor/verdicts"))
            self.assertEqual(common.service_state_dir(), Path("/x/state/inquisitor/answer-service"))
        for extra in ({}, {"XDG_STATE_HOME": ""}):
            with self.subTest(extra=extra), env(HOME="/h", **extra):
                self.assertEqual(common.verdicts_dir(), Path("/h/.local/state/inquisitor/verdicts"))
                self.assertEqual(common.service_state_dir(),
                                 Path("/h/.local/state/inquisitor/answer-service"))


class IgorRun(unittest.TestCase):
    def test_a_run_is_told_by_igor_run(self) -> None:
        # @scenario inquisitor: A run is told by IGOR_RUN
        # IGOR_RUN=igor marks the Igor's own run, and IGOR_RUN=worker a
        # worker's run.
        for value in ("igor", "worker"):
            with self.subTest(value=value), env(IGOR_RUN=value):
                self.assertEqual(common.igor_run(), value)

    def test_only_the_exact_name_and_value_mark_a_run(self) -> None:
        # @scenario inquisitor: Only the exact name and value of IGOR_RUN mark a run
        for extra in ({"IGOR_RUN_TOKEN": "t"}, {"IGOR_RUNNER": "worker"}, {"IGOR_RUN": "yes"},
                      {"IGOR_RUN": "Worker"}, {"IGOR_RUN": " igor"}, {"IGOR_RUN": ""}):
            with self.subTest(extra=extra), env(**extra):
                self.assertIsNone(common.igor_run())

    def test_a_headless_session_without_igor_run_is_no_run(self) -> None:
        # @scenario inquisitor: A headless session without IGOR_RUN searches lore
        # With no IGOR_RUN the session counts as outside any run. test_search.py
        # tests that such a session searches lore.
        with env():
            self.assertIsNone(common.igor_run())


class Shared(unittest.TestCase):
    # No scenario: the error a stub raises names what is not built and the
    # build part (P1 to P9) that owns it.
    def test_not_built_names_its_part(self) -> None:
        e = common.NotBuilt("P4", "branch-search")
        self.assertEqual((e.part, e.what), ("P4", "branch-search"))
        self.assertEqual(str(e), "branch-search is not built (owned by P4)")

    # No scenario: refuse raises Refused carrying the message as is.
    def test_refuse_raises_refused_with_its_message(self) -> None:
        with self.assertRaises(common.Refused) as caught:
            common.refuse("the file is readable by others")
        self.assertEqual(str(caught.exception), "the file is readable by others")

    # No scenario: a command prints one JSON object on one line, with
    # non-ASCII text kept as written.
    def test_print_json_prints_one_line(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            common.print_json({"version": common.VERSION, "text": "Ünïcode\nline"})
        self.assertEqual(out.getvalue(), '{"version": 1, "text": "Ünïcode\\nline"}\n')

    # No scenario: the JSON version and the exit codes the CLI documents.
    def test_exit_codes(self) -> None:
        self.assertEqual((common.VERSION, common.EXIT_REFUSED, common.EXIT_NOT_BUILT), (1, 1, 3))


if __name__ == "__main__":
    unittest.main()
