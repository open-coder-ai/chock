"""Ways a member that is on could stop judging mid-session, and the rules around old plugins, the helper and bounds."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from bundle_fixtures import BUNDLE_ID
from guardrails_support import TOGGLE
from test_bundle_off_by_default import ON_BOTH, O, R, World, choice

from chock.guardrails import cli, toggle
from chock.guardrails.plugin import MEMBERS
from chock.install import package, place

DAY = 24 * 3600


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


@pytest.fixture
def at_home(world: World, monkeypatch: pytest.MonkeyPatch) -> World:
    """`world`, with this process's home and folder those of the world."""
    monkeypatch.setenv("HOME", str(world.home))
    monkeypatch.setenv("USERPROFILE", str(world.home))
    monkeypatch.chdir(world.repo)
    return world


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _helper(world: World, *argv: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "HOME": str(world.home), "USERPROFILE": str(world.home)}
    command = [sys.executable, str(world.plugin / "scripts/chock_on.py"), *argv]
    return subprocess.run(command, cwd=world.repo, env=env, capture_output=True, text=True, check=False)


def _old_plugin(home: Path, name: str = "older-bundle") -> Path:
    """A merged plugin as chock 1.4 left it: a marker, and a member list without `default`."""
    folder = home / ".chock/marketplace/claude-code/claude" / name
    (folder / "scripts").mkdir(parents=True)
    marker = {"schema": 2, "client": "claude-code", "bundle": {"name": name}, "policies": [{"id": R}]}
    (folder / package.MARKER).write_text(json.dumps(marker), encoding="utf-8")
    listed = {"bundle": name, "members": [{"id": R, "label": "blocks"}]}
    (folder / MEMBERS).write_text(json.dumps(listed), encoding="utf-8")
    return folder


def _age(path: Path, days: int) -> None:
    then = time.time() - days * DAY
    os.utime(path, (then, then))


def _notes(world: World) -> list[Path]:
    return sorted((world.home / ".chock/state").glob("guardrails-session-on-*"))


# --- A: what a session saw never shrinks ---


def _reset_head(repo: Path) -> None:
    _git(repo, "reset", "-q", "--hard", "HEAD~1")


def _orphan_head(repo: Path) -> None:
    _git(repo, "symbolic-ref", "HEAD", "refs/heads/nothing-yet")
    (repo / TOGGLE).unlink()


@pytest.mark.parametrize("rewrite", [_reset_head, _orphan_head])
def test_a_second_start_of_a_known_session_only_adds(world: World, rewrite) -> None:
    world.write("repo", choice())
    world.commit()
    world.write("repo", choice(R, O))
    world.commit()
    world.start("s1")
    rewrite(world.repo)
    world.start("s1")
    assert world.on("s1") == ON_BOTH
    assert world.stop_refused("s1")


def test_a_session_note_in_use_outlives_another_sessions_start(world: World) -> None:
    world.write("user", choice(R, O))
    world.start("s1")
    (note,) = _notes(world)
    _age(note, 8)
    world.start("s2")
    world.write("user", choice())
    assert world.on("s1") == ON_BOTH


def test_a_hook_call_refreshes_a_note_older_than_a_day(world: World) -> None:
    world.write("user", choice(R, O))
    world.start("s1")
    (note,) = _notes(world)
    _age(note, 2)
    world.on("s1")
    assert time.time() - note.stat().st_mtime < DAY


def test_a_committed_on_needs_no_session_id(world: World) -> None:
    world.write("repo", choice(R, O))
    world.commit()
    world.write("repo", choice())
    assert world.on("") == ON_BOTH


# --- B: a git failure is not "not in HEAD" ---


def _break_git(repo: Path) -> None:
    (repo / ".git/HEAD").write_text("junk\n", encoding="utf-8")


@pytest.mark.parametrize(
    ("working", "expected"), [(None, ON_BOTH), ("{half", ON_BOTH), (choice(O), {O})], ids=["gone", "bad", "good"]
)
def test_when_head_cannot_be_read(world: World, working: str | None, expected: set) -> None:
    world.write("repo", choice(R, O))
    world.commit()
    path = world.path("repo")
    path.unlink() if working is None else world.write("repo", working)
    _break_git(world.repo)
    assert world.on("s1") == expected


def test_a_git_failure_leaves_nothing_held_once_git_answers_again(world: World) -> None:
    head = (world.repo / ".git/HEAD").read_text(encoding="utf-8")
    _break_git(world.repo)
    assert world.on("s1") == ON_BOTH
    (world.repo / ".git/HEAD").write_text(head, encoding="utf-8")
    assert world.on("s1") == set()


def test_a_head_copy_that_is_not_utf8_is_an_invalid_file(world: World) -> None:
    path = world.write("repo", "")
    path.write_bytes(b"\xff\xfe{")
    world.commit()
    path.unlink()
    assert world.on("s1") == {R}


# --- C: an older plugin keeps the older rules ---


def test_the_helper_refuses_beside_an_older_plugin(world: World) -> None:
    _old_plugin(world.home)
    done = _helper(world, R)
    assert done.returncode == 1 and "chock bundle on" in done.stderr
    assert not world.path("user").exists()


def test_a_member_list_without_a_default_is_damaged_and_keeps_every_member_on(world: World) -> None:
    listing = world.plugin / MEMBERS
    listed = json.loads(listing.read_text(encoding="utf-8"))
    del listed["default"]
    listing.write_text(json.dumps(listed), encoding="utf-8")
    cli.record(world.write("user", choice(off=(O,))))
    assert world.on("s1") == ON_BOTH, "a recorded off switches nothing: there are no older rules in this plugin"
    assert "member list is damaged" in world.start("s1")
    assert not world.stop_refused("s1")
    assert not _notes(world)


# --- D: the helper ---


def _lock(world: World) -> Path:
    state = world.home / ".chock/state"
    state.mkdir(parents=True, exist_ok=True)
    lock = state / "guardrails-add.lock"
    lock.write_text("", encoding="utf-8")
    return lock


def test_chock_bundle_waits_its_turn_behind_the_helpers_lock(at_home: World) -> None:
    _lock(at_home)
    assert cli.main(["off", R, "--bundle", BUNDLE_ID, "--scope", "user"]) == cli.EXIT_USAGE
    assert not at_home.path("user").exists()


def test_a_stale_lock_does_not_block_for_ever(world: World) -> None:
    _age(_lock(world), 1)
    assert _helper(world, R).returncode == 0


def test_the_helper_refuses_a_linked_state_folder(world: World, tmp_path: Path) -> None:
    (tmp_path / "other").mkdir()
    (world.home / ".chock").mkdir()
    (world.home / ".chock/state").symlink_to(tmp_path / "other")
    done = _helper(world, R)
    assert done.returncode == 1 and "link" in done.stderr
    assert not world.path("user").exists()


def test_a_deeply_nested_file_is_refused_without_a_traceback(world: World) -> None:
    world.write("user", "[" * 100_000)
    done = _helper(world, R)
    assert done.returncode == 1 and "Traceback" not in done.stderr


def test_the_helper_says_when_the_other_file_holds_an_off(world: World) -> None:
    world.write("repo", choice(off=(R,)))
    done = _helper(world, R)
    assert done.returncode == 0 and str(world.path("repo")) in done.stdout and "says off" in done.stdout


def test_the_helper_says_a_left_off_member_is_still_on_elsewhere(world: World) -> None:
    world.write("repo", choice(R))
    world.write("user", choice(off=(R,)))
    done = _helper(world, R)
    assert "it is on" in done.stderr and "left off, only" not in done.stderr


def test_the_helper_says_the_team_gets_a_repo_choice_once_committed(world: World) -> None:
    assert "committed" in _helper(world, R, "--scope", "repo").stdout


# --- E: bounds and text ---


def test_a_file_over_a_megabyte_is_invalid(world: World) -> None:
    world.write("user", choice(O) + " " * (1 << 20))
    assert world.on("s1") == {R}


def test_a_byte_order_mark_is_accepted(world: World) -> None:
    world.write("user", "\ufeff" + choice(O))
    assert world.on("s1") == {O}


def test_entries_that_name_nothing_here_are_counted_at_session_start(world: World) -> None:
    states = {BUNDLE_ID: {"no-such-member": "on"}, "no-such-plugin": {R: "on"}}
    world.write("user", json.dumps({"version": 1, "bundles": states}))
    assert "2 entries" in world.start("s1")


# --- F: the turn end and status ---


def test_the_turn_end_refusal_is_repeated(world: World) -> None:
    world.write("user", choice(R))
    world.start("s1")
    world.write("user", choice())
    assert world.stop_refused("s1")
    assert world.stop_refused("s1")


def test_an_invalid_personal_file_refuses_the_turn_end(world: World) -> None:
    world.start("s1")
    world.write("user", "{half")
    assert world.stop_refused("s1")


def _installed_here(world: World) -> None:
    folder = place.plugin_dir("claude-code", place.default_dest("claude-code"), BUNDLE_ID)
    shutil.copytree(world.plugin, folder)
    marker = {"schema": 2, "client": "claude-code", "bundle": {"name": BUNDLE_ID}, "policies": []}
    (folder / package.MARKER).write_text(json.dumps(marker), encoding="utf-8")


def test_status_warns_about_a_deleted_file(at_home: World, capsys: pytest.CaptureFixture[str]) -> None:
    _installed_here(at_home)
    assert cli.main(["on", R, "--bundle", BUNDLE_ID, "--scope", "user"]) == 0
    at_home.write("repo", choice(O))
    at_home.commit()
    at_home.path("user").unlink()
    at_home.path("repo").unlink()
    capsys.readouterr()
    assert cli.main(["status"]) == 0
    out = capsys.readouterr().out
    assert f"warning: {at_home.path('user')}: {toggle.DELETED}" in out
    assert f"warning: {at_home.path('repo')}" in out and "until the deletion is committed" in out


def test_status_warns_that_a_deletion_hands_an_older_plugin_to_a_looser_file(
    at_home: World, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["on", R, "--bundle", BUNDLE_ID]) == 0
    cli.record(at_home.write("user", choice(off=(R,))))
    at_home.path("repo").unlink()
    capsys.readouterr()
    assert cli.main(["status"]) == 0
    assert f"warning: {at_home.path('repo')}: deleting it hands control to" in capsys.readouterr().out
