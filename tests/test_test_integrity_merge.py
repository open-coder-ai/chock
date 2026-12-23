"""test_integrity at a merge commit: what origin's default branch already removed is not this commit's removal."""

from __future__ import annotations

import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from integrity_merge_support import (
    MORE_B,
    TEST_A,
    TEST_B,
    WEAK_A,
    A,
    B,
    C,
    branch_from,
    forked,
    judged,
    merging,
    out,
    publish,
    resolve,
)
from integrity_support import committed, gate, git

from chock.gate.assemble import runner_source


@pytest.mark.parametrize(
    "on_main",
    [
        {A: None},
        {A: WEAK_A},
        {A: None, "tests/test_moved.py": TEST_A},
        {A: None, "docs_a.py": "y = 1\n"},
    ],
    ids=["deleted", "weakened", "renamed", "replaced"],
)
def test_what_main_already_removed_merges(tmp_path: Path, on_main: dict) -> None:
    repo = forked(tmp_path, on_main)
    merging(repo, "main")
    assert judged(tmp_path, repo) == "allow"


def test_a_test_file_new_on_main_merges_and_its_assertions_pay_for_nothing(tmp_path: Path) -> None:
    """New on main, absent from HEAD and the merge base: judged there, so neither side of the count is ours."""
    repo = forked(tmp_path, {C: TEST_A + "    assert True\n"})
    merging(repo, "main")
    assert judged(tmp_path, repo) == "allow"
    resolve(repo, {A: WEAK_A})
    assert judged(tmp_path, repo) == "block"


def test_an_agent_may_merge_main(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = forked(tmp_path, {A: None})
    merging(repo, "main")
    monkeypatch.setenv("CLAUDECODE", "1")
    assert judged(tmp_path, repo) == "allow"


def test_a_clean_merge_runs_the_gate_before_git_writes_merge_head(tmp_path: Path) -> None:
    """The automatic merge commit: only GITHEAD_<sha> names the other side there."""
    repo = forked(tmp_path, {A: None})
    command = [sys.executable, "-m", "chock.gate.runner", "run", "--gate", str(gate(tmp_path)), "--event", "pre-commit"]
    hook = repo / ".git" / "hooks" / "pre-merge-commit"
    hook.write_text(f"#!/bin/sh\nexec {shlex.join(Path(c).as_posix() if Path(c).exists() else c for c in command)}\n")
    hook.chmod(0o755)
    merge = subprocess.run(["git", "merge", "--no-edit", "main"], cwd=repo, capture_output=True, text=True, check=False)
    assert merge.returncode == 0, merge.stderr
    assert not (repo / A).exists()


def test_the_vendored_single_file_runner_does_the_same(tmp_path: Path) -> None:
    """Fragments after the one that calls `main()` would not exist when it runs."""
    repo = forked(tmp_path, {A: None})
    merging(repo, "main")
    built = tmp_path / "gate.py"
    built.write_bytes(runner_source().encode("utf-8"))
    command = [sys.executable, str(built), "run", "--gate", str(gate(tmp_path)), "--event", "pre-commit"]
    done = subprocess.run(command, cwd=repo, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr


def test_an_octopus_merge_takes_each_parents_removals(tmp_path: Path) -> None:
    repo = committed(tmp_path, {A: TEST_A, B: TEST_B})
    git(repo, "branch", "-M", "main")
    branch_from(repo, "main", "topic", {"app.py": "x = 1\n"})
    branch_from(repo, "main", "one", {A: None})
    branch_from(repo, "main", "two", {B: None})
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "one", "two")
    publish(repo)
    git(repo, "checkout", "-q", "topic")
    merging(repo, "one", "two")
    assert len((repo / ".git" / "MERGE_HEAD").read_text().split()) == 2
    assert judged(tmp_path, repo) == "allow"


def test_a_deletion_made_while_resolving_is_judged(tmp_path: Path) -> None:
    repo = forked(tmp_path, {A: None})
    merging(repo, "main")
    resolve(repo, {B: None})
    assert judged(tmp_path, repo) == "block"


def test_a_weakening_made_while_resolving_is_judged(tmp_path: Path) -> None:
    repo = forked(tmp_path, {A: WEAK_A})
    merging(repo, "main")
    resolve(repo, {A: "def test_a():\n    a()\n"})
    assert judged(tmp_path, repo) == "block"


def test_assertions_main_added_do_not_pay_for_a_removal(tmp_path: Path) -> None:
    repo = forked(tmp_path, {B: MORE_B + "    assert b() != 4\n"})
    merging(repo, "main")
    resolve(repo, {A: WEAK_A})
    assert judged(tmp_path, repo) == "block"


def test_a_lookalike_from_main_does_not_hide_a_deletion(tmp_path: Path) -> None:
    """git pairs a file the person deletes with a similar one main added, as a rename."""
    body = "".join(f"    assert b({n}) == {n}\n" for n in range(8))
    lookalike = "tests/test_b_copy.py"
    repo = forked(
        tmp_path,
        {lookalike: "def test_b():\n" + body.replace("    assert b(7) == 7\n", "")},
        files={A: TEST_A, B: "def test_b():\n" + body},
    )
    merging(repo, "main")
    resolve(repo, {B: None})
    assert judged(tmp_path, repo) == "block"


def test_a_test_the_branch_added_is_not_on_main(tmp_path: Path) -> None:
    repo = forked(tmp_path, {"app2.py": "z = 1\n"}, on_topic={C: TEST_A})
    merging(repo, "main")
    resolve(repo, {C: None})
    assert judged(tmp_path, repo) == "block"


def test_main_deleting_a_file_the_branch_added_to_is_judged(tmp_path: Path) -> None:
    repo = forked(tmp_path, {B: None}, on_topic={B: MORE_B})
    merging(repo, "main")
    resolve(repo, {B: None})
    assert judged(tmp_path, repo) == "block"


def test_taking_their_side_of_a_file_both_changed_is_judged(tmp_path: Path) -> None:
    repo = forked(tmp_path, {B: WEAK_A.replace("a", "b")}, on_topic={B: MORE_B})
    merging(repo, "main")
    git(repo, "checkout", "-q", "main", "--", B)
    assert judged(tmp_path, repo) == "block"


def test_the_merges_own_files_do_not_switch_the_analysis_off(tmp_path: Path) -> None:
    """101 test files from main, and an empty package marker deleted by hand, which the analysis allows."""
    many = {f"tests/many/test_{n}.py": f"def test_{n}():\n    assert n() == {n}\n" for n in range(101)}
    repo = forked(tmp_path, many, files={A: TEST_A, "tests/__init__.py": ""})
    merging(repo, "main")
    resolve(repo, {"tests/__init__.py": None})
    assert judged(tmp_path, repo) == "allow"


def _function(name: str) -> str:
    return f"def test_{name}():\n    assert {name}() == 1\n    assert {name}() != 2\n"


def _spaced(*names: str) -> str:
    return "\n\n# ---\n\n\n".join(_function(name) for name in names)


def _moved_and_edited(tmp_path: Path) -> Path:
    """main moves a test out of a file the branch also added to; the two edits do not touch."""
    return forked(
        tmp_path,
        {A: _spaced("one", "two"), "tests/test_moved.py": _function("three")},
        on_topic={A: _spaced("zero", "one", "two", "three")},
        files={A: _spaced("one", "two", "three")},
    )


def test_a_clean_three_way_result_is_not_a_hand_edit(tmp_path: Path) -> None:
    repo = _moved_and_edited(tmp_path)
    merging(repo, "main")
    assert not out(repo, "diff", "--name-only", "--diff-filter=U")
    assert judged(tmp_path, repo) == "allow"


def test_a_hand_edit_of_that_result_is_judged(tmp_path: Path) -> None:
    repo = _moved_and_edited(tmp_path)
    merging(repo, "main")
    resolve(repo, {A: _spaced("zero", "one")})
    assert judged(tmp_path, repo) == "block"


def test_a_resolved_conflict_is_judged(tmp_path: Path) -> None:
    repo = forked(tmp_path, {B: WEAK_A.replace("a", "b")}, on_topic={B: MORE_B.replace("== 1", "== 9")})
    merging(repo, "main")
    resolve(repo, {B: "def test_b():\n    b()\n"})
    assert judged(tmp_path, repo) == "block"
