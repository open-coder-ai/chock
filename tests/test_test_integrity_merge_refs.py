"""Which other side of a merge test_integrity believes: only what origin's default branch holds."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from integrity_merge_support import (
    TEST_A,
    TEST_B,
    A,
    B,
    commit,
    forked,
    judged,
    merging,
    out,
    publish,
    resolve,
    side_branch,
)
from integrity_support import committed, git


def test_master_is_a_default_branch_too(tmp_path: Path) -> None:
    repo = forked(tmp_path, {A: None})
    git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    git(repo, "update-ref", "refs/remotes/origin/master", "main")
    merging(repo, "main")
    assert judged(tmp_path, repo) == "allow"


def test_a_branch_origin_never_had_excuses_nothing(tmp_path: Path) -> None:
    repo = side_branch(tmp_path)
    merging(repo, "side")
    assert judged(tmp_path, repo) == "block"


def test_local_main_ahead_of_origin_excuses_nothing(tmp_path: Path) -> None:
    repo = side_branch(tmp_path)
    git(repo, "update-ref", "refs/heads/main", "side")
    merging(repo, "main")
    assert judged(tmp_path, repo) == "block"


def test_origin_head_pointed_elsewhere_excuses_nothing(tmp_path: Path) -> None:
    repo = side_branch(tmp_path)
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
    repo = side_branch(tmp_path)
    git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    git(repo, kind, "refs/remotes/origin/master", "side")
    merging(repo, "side")
    assert judged(tmp_path, repo) == "block"


def test_origin_master_counts_only_without_origin_main(tmp_path: Path) -> None:
    repo = side_branch(tmp_path)
    git(repo, "update-ref", "refs/remotes/origin/master", "side")
    merging(repo, "side")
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
    repo = side_branch(tmp_path)
    monkeypatch.setenv("GITHEAD_" + out(repo, "rev-parse", "side"), "side")
    resolve(repo, {A: None})
    assert judged(tmp_path, repo) == "block"


def test_a_replaced_commit_does_not_rewrite_the_other_side(tmp_path: Path) -> None:
    repo = side_branch(tmp_path)
    git(repo, "replace", "main", "side")
    merging(repo, "side")
    resolve(repo, {A: None})
    assert judged(tmp_path, repo) == "block"
