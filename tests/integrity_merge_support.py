"""A repository with `main`, a branch and origin's default ref, for test_integrity at a merge commit."""

from __future__ import annotations

import subprocess
from pathlib import Path

from integrity_support import committed, gate, git, put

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


def side_branch(tmp_path: Path) -> Path:
    """A branch of the agent's own, never on origin, that deleted a test without a hook seeing it."""
    repo = forked(tmp_path, {"app2.py": "z = 1\n"})
    branch_from(repo, "main", "side", {A: None})
    git(repo, "checkout", "-q", "topic")
    return repo
