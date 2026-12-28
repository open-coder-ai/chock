"""A picked plugin while git cannot read HEAD, and where an `on` in one file overrides an `off` in another."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from test_bundle_off_by_default import ON_BOTH, O, R, choice
from upgrade_world import Rebuilt


@pytest.fixture
def picked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Rebuilt:
    world = Rebuilt(tmp_path, monkeypatch)
    world.install()
    return world


def _break(repo: Path) -> Callable[[], None]:
    """Make git refuse to read the repository at `repo`; returns what repairs it."""
    config = repo / ".git" / "config"
    before = config.read_text(encoding="utf-8")
    config.write_text("[core]\n\trepositoryformatversion = 99\n", encoding="utf-8")
    return lambda: config.write_text(before, encoding="utf-8")


def test_an_off_written_after_git_failed_still_waits_for_the_next_session(picked: Rebuilt) -> None:
    repair = _break(picked.repo)
    picked.start("s1")
    assert picked.on("s1") == ON_BOTH
    repair()
    picked.write("user", choice(off=(O,)))
    assert picked.on("s1") == ON_BOTH
    assert picked.stop_refused("s1")
    assert picked.on("s2") == {R}


def test_only_what_is_on_because_git_failed_is_left_out_of_the_note(picked: Rebuilt) -> None:
    picked.write("user", choice(off=(O,)))
    repair = _break(picked.repo)
    assert picked.on("s1") == ON_BOTH, "HEAD might say on"
    repair()
    assert picked.on("s1") == {R}
    picked.write("user", choice(off=(R, O)))
    assert picked.on("s1") == {R}, "R was on because it was picked, so it was noted"


def test_a_repository_off_git_cannot_confirm_stays_on_and_is_said_so(picked: Rebuilt) -> None:
    picked.write("repo", choice(off=(O,)))
    picked.commit()
    repair = _break(picked.repo)
    assert picked.on("s1") == ON_BOTH
    said = picked.start("s2")
    assert f"could not be read from git, so these stay on: {O}" in said
    assert "until the removal is committed" not in said
    env = {**os.environ, "HOME": str(picked.home), "USERPROFILE": str(picked.home)}
    helper = [sys.executable, str(picked.plugin / "scripts" / "chock_on.py"), O, "--scope", "repo"]
    proc = subprocess.run(helper, cwd=picked.repo, env=env, capture_output=True, text=True, check=False)
    assert "could not be read from git" in proc.stderr and "not committed" not in proc.stderr
    repair()
    assert picked.on("s1") == {R}, "it was on only because git failed"


def test_an_on_that_overrides_an_off_is_named_at_session_start(picked: Rebuilt) -> None:
    picked.write("repo", choice(off=(O,)))
    picked.commit()
    picked.write("user", choice(O))
    said = picked.start("s1")
    assert f"on although a file says off, because another says on: {O} (off in {picked.path('repo')})" in said
    picked.write("user", choice())
    assert "although" not in picked.start("s2")


def test_the_skill_keeps_the_helper_from_a_guard_a_person_switched_off(picked: Rebuilt) -> None:
    skill = next(picked.plugin.rglob("customize-guardrails/SKILL.md")).read_text(encoding="utf-8")
    assert "not for a guard a person switched off" in " ".join(skill.split())
    assert "leaves an existing `off` entry alone" not in skill
