"""`git clean -fd` over the state folder: the guard's reading of the ignore files against real git's."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from test_guardrails_protect import IMPL

sys.path.insert(0, str(IMPL))

from chock_guardrails_protect import refusal

ROOT = Path(__file__).resolve().parents[1]
CORPUS = json.loads((ROOT / "tests" / "fixtures" / "gitclean_ignores.json").read_text(encoding="utf-8"))
ORDINARY = {**CORPUS["ordinary"], "this-repository": (ROOT / ".gitignore").read_text(encoding="utf-8")}
HOSTILE = CORPUS["hostile"]
#: How chock's line stands in an ordinary file: absent, or appended as the scaffold does.
LINES = {"none": "", "state": ".chock/state/\n", "whole": ".chock/\n"}
FIVE = ("bang-star", "bang-glob-state", "bang-state-dir", "leading-space", "nested-bang-state")
#: Refused although git keeps the folder: the price of not following git where the line alone cannot settle it.
STRICTER = {"all-ignored-then-dirs"}
CASES = {
    f"{name}+{line}": {".gitignore": f"{text}\n{added}"}
    for name, text in ORDINARY.items()
    for line, added in LINES.items()
} | HOSTILE


@pytest.fixture(autouse=True)
def _own_git_settings(own_home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(own_home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(own_home / "none"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


def _make(root: Path, files: dict[str, str], *, settings: bool) -> Path:
    (root / ".chock" / "state" / "sub").mkdir(parents=True)
    for file in (".chock/state/s.jsonl", ".chock/state/sub/t.json"):
        (root / file).write_text("{}", encoding="utf-8")
    _git(root, "init", "-q")
    for file, text in files.items():
        (root / file).parent.mkdir(parents=True, exist_ok=True)
        (root / file).write_bytes(text.encode())
    if settings:
        for file in (".chock/guardrails.json", ".chock/chock-log.json"):
            (root / file).write_text("{}", encoding="utf-8")
        _git(root, "add", "-f", ".chock/guardrails.json", ".chock/chock-log.json")
    return root


def _git_takes(root: Path, state: str = ".chock/state/", cwd: str = ".") -> bool:
    """Whether `git clean -fd` removes the state folder, a folder above it, or anything inside."""
    said = _git(root / cwd, "clean", "-fdn").splitlines()
    removed = [os.path.relpath(root / cwd / line.removeprefix("Would remove "), root) for line in said]
    inside = [f"{path}/" for path in removed]
    return any(state.startswith(path) or path.startswith(state) for path in inside)


def _old_allows(root: Path) -> bool:
    """`main`'s reading before this change: stripped lines of two files, in no order."""
    lines: set[str] = set()
    for file in (root / ".gitignore", root / ".git" / "info" / "exclude"):
        if file.exists():
            lines.update(line.strip() for line in file.read_text(encoding="utf-8").splitlines())
    if any(line.startswith("!") and ".chock" in line for line in lines):
        return False
    forms = (".chock/state", ".chock")
    return any(f"{lead}{form}{tail}" in lines for form in forms for lead in ("", "/") for tail in ("", "/"))


def test_the_corpus_is_large_enough_and_half_ordinary() -> None:
    assert len(ORDINARY) + len(HOSTILE) >= 60
    assert len(ORDINARY) >= len(HOSTILE)


@pytest.mark.parametrize("name", FIVE)
def test_a_re_included_or_misread_state_folder_stops_a_clean(tmp_path: Path, name: str) -> None:
    root = _make(tmp_path / "repo", HOSTILE[name], settings=True)
    assert _git_takes(root), "git itself keeps the folder: the case proves nothing"
    assert refusal("git clean -fd", root)


@pytest.mark.parametrize("settings", [True, False], ids=["tracked-settings", "bare"])
@pytest.mark.parametrize("name", CASES)
def test_the_guard_is_never_looser_than_git(tmp_path: Path, name: str, settings: bool) -> None:
    root = _make(tmp_path / "repo", CASES[name], settings=settings)
    takes, refused = _git_takes(root), refusal("git clean -fd", root) is not None
    assert refused or not takes, "allowed a clean that removes the state folder"
    if name.split("+", maxsplit=1)[0] in ORDINARY and refused and _old_allows(root):
        assert takes, "a new refusal of an ordinary file"
    elif refused and settings and not takes and _old_allows(root):
        assert name in STRICTER


#: A repository nested in the tree: its state folder is judged through the ignore files on the way down.
NESTED = {
    "kept": {".gitignore": "pkg/.chock/state/\n"},
    "above": {".gitignore": "pkg/.chock/state/\n", "pkg/.gitignore": "!state/\n"},
    "beside": {".gitignore": "pkg/.chock/state/\n", "pkg/.chock/.gitignore": "!state/\n"},
    "anchored-there": {".gitignore": "pkg/.chock/state/\n", "pkg/.gitignore": "!/.chock/state\n"},
    "unrelated": {".gitignore": "pkg/.chock/state/\n", "pkg/.gitignore": "!keep.txt\n/dist\n"},
}


@pytest.mark.parametrize("name", NESTED)
def test_a_nested_state_folder_reads_the_ignore_files_above_it(tmp_path: Path, name: str) -> None:
    root = _make(tmp_path / "repo", {}, settings=False)
    (root / ".chock").rename(root / "moved")
    (root / "pkg").mkdir()
    (root / "moved").rename(root / "pkg" / ".chock")
    for file, text in NESTED[name].items():
        (root / file).write_text(text, encoding="utf-8")
    takes = _git_takes(root, "pkg/.chock/state/", "pkg")
    assert takes == (name not in ("kept", "unrelated"))
    assert (refusal("git clean -fd", root / "pkg") is not None) == takes


@pytest.mark.skipif(os.name == "nt", reason="symlinks need a privilege on Windows")
def test_a_linked_gitignore_counts_for_nothing_as_in_git(tmp_path: Path) -> None:
    root = _make(tmp_path / "repo", {"rules": ".chock/state/\n"}, settings=True)
    (root / ".gitignore").symlink_to("rules")
    assert _git_takes(root)
    assert refusal("git clean -fd", root)
