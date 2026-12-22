"""The third review: an empty word is no separator, glob work is bounded, and text that runs is judged."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_guardrails_protect import GUARD, IMPL

sys.path.insert(0, str(IMPL))

LOG = ".chock/chock-log.json"
MARKER = "plugin/chock.selection.json"

#: 1. An empty quoted word must not hide the files a delete goes on to take.
EMPTY_WORD = [
    f"rm build/* '' cat {LOG}",
    f'rm build/* "" cat {LOG}',
    f"rm build/* '' cat {MARKER}",
    f"mv build/* '' head {MARKER}",
    f"rm build/* a'' '' tail {LOG}",
]
#: 3 to 6. Text that runs, and deletes that reach what is protected from further away.
RUNS = [
    "cat <(rm -rf .chock)",
    "echo >(rm -rf .chock)",
    "git commit -F <(rm -rf .chock)",
    "printf 'rm -rf .chock\\n' | sh",
    "echo 'rm -rf\\t.chock\\n' | bash",
    "git -c core.pager='rm -rf .chock' log",
    "git -c core.editor='rm -rf .chock' commit",
    "git -c diff.external='rm -rf .chock' diff",
    "git -c core.sshCommand='rm -rf .chock' fetch",
    "cd .chock && ls | xargs rm -rf",
    "find . -newer x -delete",
    "rm -rf ~/{w,x}ork",
]
#: 6, from the home folder, where a repository with a settings folder sits two levels down.
FROM_HOME = ["rm -rf work", "mv work /tmp/gone", "rm -rf ./work/"]
#: 7. A clean or stash of untracked files, where one of these is untracked.
UNTRACKED = ["git clean -f", "git clean -fd", "git stash -u"]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "home" / "work" / "repo"
    for folder in (".chock/state", "build", "plugin"):
        (root / folder).mkdir(parents=True)
    for file in (".chock/guardrails.json", MARKER, LOG, "build/x"):
        (root / file).write_text("{}", encoding="utf-8")
    (root / ".chock" / "state" / ".gitignore").write_text("*\n", encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "t")
    _git(root, "config", "user.email", "t@example.invalid")
    _git(root, "add", ".chock/guardrails.json", LOG)
    _git(root, "commit", "-qm", "start", "--no-gpg-sign")
    return root


def _run(command: str, cwd: Path, home: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "CHOCK_RAW_COMMAND": command, "HOME": str(home)}
    return subprocess.run(
        [sys.executable, "-B", str(GUARD)], cwd=cwd, env=env, capture_output=True, text=True, check=False
    )


@pytest.mark.parametrize("command", EMPTY_WORD + RUNS)
def test_a_last_edge_is_refused(repo: Path, command: str) -> None:
    proc = _run(command, repo, repo.parents[1])
    assert proc.returncode == 1, (proc.stdout, proc.stderr)


@pytest.mark.parametrize("command", FROM_HOME)
def test_a_folder_holding_a_repository_two_levels_down_is_refused(repo: Path, command: str) -> None:
    home = repo.parents[1]
    assert _run(command, home, home).returncode == 1


@pytest.mark.parametrize("command", UNTRACKED)
def test_an_unignored_state_folder_or_untracked_log_settings_stop_a_clean(repo: Path, command: str) -> None:
    home = repo.parents[1]
    assert _run(command, repo, home).returncode == 0
    (repo / ".chock" / "state" / ".gitignore").unlink()
    assert _run(command, repo, home).returncode == 1, "state not ignored"
    (repo / ".chock" / "state" / ".gitignore").write_text("*\n", encoding="utf-8")
    _git(repo, "rm", "-q", "--cached", LOG)
    assert _run(command, repo, home).returncode == 1, "log settings untracked"


def _adopted(repo: Path, ignored: str, where: str = ".gitignore") -> Path:
    """The layout `chock` scaffolds: the state folder ignored from the top, with no `.gitignore` of its own."""
    (repo / ".chock" / "state" / ".gitignore").unlink()
    (repo / where).write_text(ignored, encoding="utf-8")
    return repo


@pytest.mark.parametrize(
    ("ignored", "where"),
    [
        (".chock/state/\n", ".gitignore"),
        ("build/\n/.chock/state  \n", ".gitignore"),
        (".chock/\n", ".gitignore"),
        (".chock/state/\n", ".git/info/exclude"),
    ],
    ids=["scaffold", "anchored", "whole-folder", "exclude-file"],
)
@pytest.mark.parametrize("command", UNTRACKED)
def test_a_state_folder_ignored_from_the_top_does_not_stop_a_clean(
    repo: Path, command: str, ignored: str, where: str
) -> None:
    assert _run(command, _adopted(repo, ignored, where), repo.parents[1]).returncode == 0


@pytest.mark.parametrize("ignored", [".chock/state/\n!.chock/state/x\n", "build/\n", ".chock/state/x\n"])
@pytest.mark.parametrize("command", UNTRACKED)
def test_a_state_folder_not_surely_ignored_stops_a_clean(repo: Path, command: str, ignored: str) -> None:
    assert _run(command, _adopted(repo, ignored), repo.parents[1]).returncode == 1


def test_a_clean_of_ignored_files_takes_the_state_folder_all_the_same(repo: Path) -> None:
    assert _run("git clean -fdx", _adopted(repo, ".chock/state/\n"), repo.parents[1]).returncode == 1


def test_a_nested_state_folder_needs_a_line_for_its_own_path(repo: Path) -> None:
    nested = repo / "pkg" / ".chock" / "state"
    nested.mkdir(parents=True)
    _adopted(repo, ".chock/state/\n")
    assert _run("git clean -fd", repo / "pkg", repo.parents[1]).returncode == 1
    (repo / ".gitignore").write_text(".chock/state/\npkg/.chock/state/\n", encoding="utf-8")
    assert _run("git clean -fd", repo / "pkg", repo.parents[1]).returncode == 0


@pytest.mark.parametrize("command", UNTRACKED)
def test_a_linked_worktree_reads_its_own_index(repo: Path, command: str) -> None:
    linked = repo.parent / "linked"
    _git(repo, "worktree", "add", "-q", str(linked))
    assert (linked / ".git").is_file()
    assert _run(command, linked, repo.parents[1]).returncode == 0


@pytest.mark.parametrize("globs", [100, 1000])
def test_many_globs_over_a_large_folder_are_decided_in_time(repo: Path, globs: int) -> None:
    from chock_guardrails_protect import refusal  # the guard's own folder, added to the path above

    large = repo / "large"
    large.mkdir()
    for i in range(30_000):
        (large / f"f{i}").touch()
    command = "rm " + " ".join(f"large/f{i}*" for i in range(globs))
    started = time.monotonic()
    refusal(command, repo)
    assert time.monotonic() - started < 1.0


def test_a_few_globs_over_an_ordinary_folder_are_still_lifted(repo: Path) -> None:
    assert _run("rm build/*.o build/*.a build/x*", repo, repo.parents[1]).returncode == 0
