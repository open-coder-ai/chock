"""At a merge, a file both sides changed: its mode, and the lines the other parent itself removed."""

from __future__ import annotations

from pathlib import Path

import pytest
from integrity_merge_support import A, forked, judged, merging, out, publish, resolve
from integrity_support import git

MOVED = "tests/test_moved.py"


def _function(name: str, value: int = 1) -> str:
    return f"def test_{name}():\n    assert {name}() == {value}\n    assert {name}() != 9\n"


def _spaced(*functions: str) -> str:
    return "\n\n# ---\n\n\n".join(functions)


def _moved_and_conflicting(tmp_path: Path, *, moved: bool = True) -> Path:
    """main takes `three` out of the file (into another, or nowhere) and both sides change what `one` asserts."""
    repo = forked(
        tmp_path,
        {A: _spaced(_function("one", 2), _function("two")), MOVED: _function("three") if moved else "x = 1\n"},
        on_topic={A: _spaced(_function("one", 3), _function("two"), _function("three"))},
        files={A: _spaced(_function("one"), _function("two"), _function("three"))},
    )
    merging(repo, "main")
    assert out(repo, "diff", "--name-only", "--diff-filter=U") == A
    return repo


def test_tests_main_moved_are_not_lost_by_a_resolved_conflict(tmp_path: Path) -> None:
    repo = _moved_and_conflicting(tmp_path)
    resolve(repo, {A: _spaced(_function("one", 3), _function("two"))})
    assert judged(tmp_path, repo) == "allow"


@pytest.mark.parametrize(
    "resolved",
    [
        _spaced(_function("one", 3)),
        _spaced(_function("one", 3), "def test_two():\n    two()\n"),
    ],
    ids=["a-test-main-kept", "its-assertions"],
)
def test_a_line_main_kept_is_still_a_loss(tmp_path: Path, resolved: str) -> None:
    repo = _moved_and_conflicting(tmp_path)
    resolve(repo, {A: resolved})
    assert judged(tmp_path, repo) == "block"


def test_a_parent_origin_does_not_hold_excuses_no_line(tmp_path: Path) -> None:
    repo = _moved_and_conflicting(tmp_path, moved=False)
    publish(repo, "main~1")
    resolve(repo, {A: _spaced(_function("one", 3), _function("two"))})
    assert judged(tmp_path, repo) == "block"


def test_a_test_turned_into_a_link_is_not_the_merges_result(tmp_path: Path) -> None:
    """The same bytes as the clean three-way result, stored as a symlink: nothing runs it."""
    repo = forked(
        tmp_path,
        {A: _spaced(_function("one"), _function("two")), MOVED: _function("three")},
        on_topic={A: _spaced(_function("zero"), _function("one"), _function("two"), _function("three"))},
        files={A: _spaced(_function("one"), _function("two"), _function("three"))},
    )
    merging(repo, "main")
    assert judged(tmp_path, repo) == "allow"
    blob = out(repo, "rev-parse", f":{A}")
    git(repo, "update-index", "--cacheinfo", f"120000,{blob},{A}")
    assert judged(tmp_path, repo) == "block"


def test_an_excuse_covers_only_copies_this_merge_takes_away(tmp_path: Path) -> None:
    """Both sides dropped one copy of a line that stood twice; dropping the copy main keeps is a loss."""

    def both(first: bool, second: bool, third: int) -> str:
        shared = "    assert shared() == 1\n"
        return _spaced(
            "def test_a():\n" + shared * first + "    assert a() == 1\n",
            "def test_b():\n" + shared * second + "    assert b() == 1\n",
            _function("c", third),
        )

    repo = forked(
        tmp_path, {A: both(False, True, 2)}, on_topic={A: both(True, False, 3)}, files={A: both(True, True, 1)}
    )
    merging(repo, "main")
    assert out(repo, "diff", "--name-only", "--diff-filter=U") == A
    resolve(repo, {A: both(False, False, 3)})
    assert judged(tmp_path, repo) == "block"
