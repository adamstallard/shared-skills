"""Tests for contracts.py: each worked example, and each stored copy of the
JSON igor relies on, under fixtures/json/ is a value of the TypedDict it
illustrates, with every required key, no key the type lacks, and every value
of its type."""

import json
import types
import typing
import unittest
from pathlib import Path
from typing import Any, Literal, cast, get_args, get_origin

import contracts

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "json"

# Each fixture by the type it holds; a file holding a list maps to list[<type>].
SHAPES: dict[str, Any] = {
    "branch-search.json": contracts.BranchSearchResult,
    "file-answer.json": contracts.FileAnswerResult,
    "file-answer-none.json": contracts.FileAnswerResult,
    "log-input-answer.json": contracts.LogInput,
    "log-input-handled.json": contracts.LogInput,
    "log-input-miss.json": contracts.LogInput,
    "log-input-question.json": contracts.LogInput,
    "log-result.json": list[contracts.LogResult],
    "lore-input.json": contracts.LoreInput,
    "miss-check-backed.json": contracts.MissCheckResult,
    "miss-check-unbacked.json": contracts.MissCheckResult,
    "questions-input.json": contracts.QuestionsInput,
    "questions-input-category.json": contracts.QuestionsInput,
    "search-input.json": contracts.SearchInput,
    "search.json": contracts.SearchResult,
    "second-call-lines.json": list[contracts.SecondCallLine],
    "tag.json": list[contracts.TagResult],
    "verdict-record.json": contracts.VerdictRecord,
    "verdict-record-category.json": contracts.VerdictRecord,
    "verdicts-input.json": contracts.VerdictsInput,
}


def problems(value: Any, kind: Any, where: str = "$") -> list[str]:
    """Why value is not a value of kind, as one line per problem; empty
    when it is."""
    if kind is Any or kind is object:
        return []
    if kind is None or kind is type(None):
        return [] if value is None else [f"{where}: {value!r} is not null"]
    origin = get_origin(kind)
    if origin is Literal:
        return [] if value in get_args(kind) and type(value) in (str, int, bool) else \
            [f"{where}: {value!r} is not one of {get_args(kind)}"]
    if origin in (typing.Union, types.UnionType):
        options = [problems(value, k, where) for k in get_args(kind)]
        return [] if any(not p for p in options) else \
            [f"{where}: {value!r} fits none of {get_args(kind)}"]
    if origin is list:
        if not isinstance(value, list):
            return [f"{where}: {value!r} is not a list"]
        (item,) = get_args(kind)
        return [p for i, v in enumerate(cast(list[Any], value)) for p in problems(v, item, f"{where}[{i}]")]
    if origin is dict:
        if not isinstance(value, dict):
            return [f"{where}: {value!r} is not an object"]
        _, v_kind = get_args(kind)
        return [p for k, v in cast(dict[str, Any], value).items() for p in problems(v, v_kind, f"{where}.{k}")]
    if typing.is_typeddict(kind):
        if not isinstance(value, dict):
            return [f"{where}: {value!r} is not an object"]
        obj = cast(dict[str, Any], value)
        hints = typing.get_type_hints(kind)
        required = cast(frozenset[str], getattr(kind, "__required_keys__"))
        out = [f"{where}: lacks {k!r}" for k in sorted(required - set(obj))]
        out += [f"{where}: {k!r} is no key of {kind.__name__}" for k in sorted(set(obj) - set(hints))]
        for k, v in obj.items():
            if k in hints:
                out += problems(v, hints[k], f"{where}.{k}")
        return out
    if kind is float:
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    elif kind is int:
        ok = isinstance(value, int) and not isinstance(value, bool)
    else:
        ok = isinstance(value, kind)
    return [] if ok else [f"{where}: {value!r} is not {getattr(kind, '__name__', kind)}"]


class Fixtures(unittest.TestCase):
    # No scenario: the tests of several modules read these fixtures, so
    # each must fit its type.
    def test_each_fixture_fits_its_type(self) -> None:
        for name, kind in SHAPES.items():
            with self.subTest(name=name):
                value = json.loads((FIXTURES / name).read_text())
                self.assertEqual(problems(value, kind), [])

    # No scenario: a fixture added without a type here would go unchecked.
    def test_every_fixture_has_a_type(self) -> None:
        self.assertEqual(sorted(p.name for p in FIXTURES.glob("*.json")), sorted(SHAPES))

    # No scenario: every top-level shape requires an int "version".
    def test_every_top_level_shape_requires_version(self) -> None:
        for name, kind in SHAPES.items():
            top = get_args(kind)[0] if get_origin(kind) is list else kind
            if top is contracts.SecondCallLine:
                continue  # vet's second call prints it inside its output, never alone
            with self.subTest(name=name):
                self.assertIn("version", cast(frozenset[str], getattr(top, "__required_keys__")))
                self.assertIs(typing.get_type_hints(top)["version"], int)

    def test_the_branch_search_reasons_and_landed_values_are_a_closed_list(self) -> None:
        # @scenario inquisitor: The JSON's reasons and landed values are a closed list
        # The contract's part: a BranchHit's reason is one of the seven the
        # spec lists, and its landed is true, false or null.
        self.assertEqual(set(get_args(contracts.InputReason)), {
            "unconfirmed", "permission unreadable", "unanswered", "miss", "superseded",
            "unreadable", "input"})
        hit = typing.get_type_hints(contracts.BranchHit)
        self.assertEqual(problems(None, hit["landed"]), [])
        self.assertEqual(problems(True, hit["landed"]), [])
        self.assertNotEqual(problems("yes", hit["landed"]), [])
        base: dict[str, Any] = {"path": "questions/x.md", "question": "Q?", "answer": None,
                                "label": "input", "landed": None}
        self.assertEqual(problems({**base, "reason": "miss"}, contracts.BranchHit), [])
        self.assertNotEqual(problems({**base, "reason": "stale"}, contracts.BranchHit), [])

    # No scenario: the checker above refuses what does not fit, so the
    # fixture test cannot pass vacuously.
    def test_the_checker_refuses_what_does_not_fit(self) -> None:
        good: dict[str, Any] = {"version": 1, "status": "pushed", "path": None}
        self.assertEqual(problems(good, contracts.LogResult), [])
        for bad in ({"status": "pushed", "path": None},
                    {**good, "extra": 1},
                    {**good, "status": "lost"},
                    {**good, "version": True},
                    {**good, "path": 3}):
            with self.subTest(bad=bad):
                self.assertNotEqual(problems(bad, contracts.LogResult), [])
        self.assertNotEqual(problems([good, {"version": 1}], list[contracts.LogResult]), [])
        self.assertNotEqual(problems({"version": 1, "verdicts": [
            {"question": 1, "verdict": "ask", "field": {"where": 1}}]}, contracts.VerdictsInput), [])


if __name__ == "__main__":
    unittest.main()
