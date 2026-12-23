"""test_integrity at a merge commit: what origin's default branch already removed is not this commit's removal."""

from __future__ import annotations

import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from integrity_support import committed, gate, git, put

from chock.gate.assemble import runner_source
from chock.gate.runner import judge

TEST_A = "def test_a():\n    assert a() == 1\n    assert a() != 2\n"
TEST_B = "def test_b():\n    assert b() == 1\n    assert b() != 2\n"
WEAK_A = "def test_a():\n    assert a() == 1\n"
MORE_B = TEST_B + "    assert b() != 3\n"
A, B, C = "tests/test_a.py", "tests/test_b.py", "tests/test_c.py"


def out(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo: Path, files: dict[str, str | None], message: str = "c") -> None:
    put(repo, files)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message, "--allow-empty")


def branch_from(repo: Path, start: str, name: str, files: dict[str, str | None]) -> None:
    git(repo, "checkout", "-q", "-b", name, start)
    commit(repo, files, name)


def publish(repo: Path, ref: str = "main") -> None:
    """What a fetch leaves: origin's default branch at `ref`."""
    git(repo, "update-ref", "refs/remotes/origin/main", ref)


def forked(tmp_path: Path, on_main: dict, on_topic: dict | None = None, files: dict | None = None) -> Path:
    """`main` and `topic` forked from one base, both moved on, `topic` checked out and origin's main at `main`."""
    repo = committed(tmp_path, files or {A: TEST_A, B: TEST_B})
    git(repo, "branch", "-M", "main")
    branch_from(repo, "main", "topic", on_topic or {"app.py": "x = 1\n"})
    git(repo, "checkout", "-q", "main")
    commit(repo, on_main)
    publish(repo)
    git(repo, "checkout", "-q", "topic")
    return repo


def merging(repo: Path, *heads: str) -> None:
    """A merge stopped before its commit; a conflict leaves the index for the caller to resolve."""
    subprocess.run(["git", "merge", "-q", "--no-ff", "--no-commit", *heads], cwd=repo, check=False, capture_output=True)


def judged(tmp_path: Path, repo: Path, event: str = "pre-commit") -> str:
    return judge(gate(tmp_path), event, None, repo)[1]


def resolve(repo: Path, files: dict[str, str | None]) -> None:
    put(repo, files)
    git(repo, "add", "-A")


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


def test_master_is_a_default_branch_too(tmp_path: Path) -> None:
    repo = forked(tmp_path, {A: None})
    git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    git(repo, "update-ref", "refs/remotes/origin/master", "main")
    merging(repo, "main")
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


def _side(tmp_path: Path) -> Path:
    """A branch of the agent's own, never on origin, that deleted a test without a hook seeing it."""
    repo = forked(tmp_path, {"app2.py": "z = 1\n"})
    branch_from(repo, "main", "side", {A: None})
    git(repo, "checkout", "-q", "topic")
    return repo


def test_a_branch_origin_never_had_excuses_nothing(tmp_path: Path) -> None:
    repo = _side(tmp_path)
    merging(repo, "side")
    assert judged(tmp_path, repo) == "block"


def test_local_main_ahead_of_origin_excuses_nothing(tmp_path: Path) -> None:
    repo = _side(tmp_path)
    git(repo, "update-ref", "refs/heads/main", "side")
    merging(repo, "main")
    assert judged(tmp_path, repo) == "block"


def test_origin_head_pointed_elsewhere_excuses_nothing(tmp_path: Path) -> None:
    repo = _side(tmp_path)
    git(repo, "update-ref", "refs/remotes/origin/side", "side")
    git(repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/side")
    merging(repo, "side")
    assert judged(tmp_path, repo) == "block"


def test_without_origin_the_merge_is_judged_as_before(tmp_path: Path) -> None:
    repo = forked(tmp_path, {A: None})
    git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    merging(repo, "main")
    assert judged(tmp_path, repo) == "block"


@pytest.mark.parametrize("text", ["not a commit\n", "0" * 40 + "\n", "", "main\n"])
def test_an_unreadable_merge_head_excuses_nothing(tmp_path: Path, text: str) -> None:
    repo = forked(tmp_path, {A: None})
    merging(repo, "main")
    (repo / ".git" / "MERGE_HEAD").write_text(text)
    assert judged(tmp_path, repo) == "block"


def test_an_old_commit_written_into_merge_head_excuses_nothing(tmp_path: Path) -> None:
    """A commit of origin's main from before the test existed does not hold the test's removal."""
    repo = committed(tmp_path, {B: TEST_B})
    git(repo, "branch", "-M", "main")
    old = out(repo, "rev-parse", "HEAD")
    commit(repo, {A: TEST_A})
    publish(repo)
    git(repo, "checkout", "-q", "-b", "topic")
    (repo / ".git" / "MERGE_HEAD").write_text(old + "\n")
    resolve(repo, {A: None})
    assert judged(tmp_path, repo) == "block"


def test_a_removal_main_later_undid_excuses_nothing(tmp_path: Path) -> None:
    """Every commit main ever held is its ancestor, so what main holds now decides."""
    repo = forked(tmp_path, {A: None})
    removed = out(repo, "rev-parse", "main")
    git(repo, "checkout", "-q", "main")
    commit(repo, {A: TEST_A})
    publish(repo)
    git(repo, "checkout", "-q", "topic")
    merging(repo, removed)
    assert judged(tmp_path, repo) == "block"


@pytest.mark.parametrize("kind", ["branch", "tag"])
def test_a_local_name_spelled_like_a_remote_ref_excuses_nothing(tmp_path: Path, kind: str) -> None:
    repo = _side(tmp_path)
    git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    git(repo, kind, "refs/remotes/origin/master", "side")
    merging(repo, "side")
    assert judged(tmp_path, repo) == "block"


def test_origin_master_counts_only_without_origin_main(tmp_path: Path) -> None:
    repo = _side(tmp_path)
    git(repo, "update-ref", "refs/remotes/origin/master", "side")
    merging(repo, "side")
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


def _criss_cross(tmp_path: Path) -> Path:
    """Each branch merged the other once, so they have two merge bases; main then deletes a test."""
    repo = forked(tmp_path, {"app2.py": "z = 1\n"})
    first_topic = out(repo, "rev-parse", "topic")
    git(repo, "merge", "-q", "--no-ff", "main")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", first_topic)
    commit(repo, {A: None})
    publish(repo)
    git(repo, "checkout", "-q", "topic")
    assert len(out(repo, "merge-base", "--all", "HEAD", "main").split()) == 2
    merging(repo, "main")
    return repo


def test_two_merge_bases_still_take_mains_deletion(tmp_path: Path) -> None:
    repo = _criss_cross(tmp_path)
    assert not (repo / A).exists()
    assert judged(tmp_path, repo) == "allow"


def test_two_merge_bases_still_judge_a_deletion_made_by_hand(tmp_path: Path) -> None:
    repo = _criss_cross(tmp_path)
    resolve(repo, {B: None})
    assert judged(tmp_path, repo) == "block"


def _shallow(tmp_path: Path, depth: int) -> Path:
    source = forked(tmp_path, {A: None})
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", "--depth", str(depth), "--no-single-branch", "--branch", "topic",
        source.as_uri(), str(clone))  # fmt: skip
    git(clone, "config", "user.email", "t@example.com")
    git(clone, "config", "user.name", "t")
    # The clone's origin/main is the source's local main, which holds the deletion.
    subprocess.run(
        ["git", "merge", "-q", "--no-ff", "--no-commit", "--allow-unrelated-histories", "origin/main"],
        cwd=clone,
        check=False,
        capture_output=True,
    )
    return clone


def test_a_shallow_clone_without_the_base_judges_the_deletion(tmp_path: Path) -> None:
    clone = _shallow(tmp_path, 1)
    resolve(clone, {A: None})
    assert judged(tmp_path, clone) == "block"


def test_a_shallow_clone_with_the_base_judges_a_hand_deletion(tmp_path: Path) -> None:
    clone = _shallow(tmp_path, 2)
    assert judged(tmp_path, clone) == "allow"
    resolve(clone, {B: None})
    assert judged(tmp_path, clone) == "block"


def test_a_faked_githead_gains_nothing_origin_did_not_remove(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _side(tmp_path)
    monkeypatch.setenv("GITHEAD_" + out(repo, "rev-parse", "side"), "side")
    resolve(repo, {A: None})
    assert judged(tmp_path, repo) == "block"


def test_a_replaced_commit_does_not_rewrite_the_other_side(tmp_path: Path) -> None:
    repo = _side(tmp_path)
    git(repo, "replace", "main", "side")
    merging(repo, "side")
    resolve(repo, {A: None})
    assert judged(tmp_path, repo) == "block"
