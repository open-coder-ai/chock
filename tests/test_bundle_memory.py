"""What a session remembers, and what happens when that memory, git or a lock cannot be trusted."""

from __future__ import annotations

import shutil
import stat
import subprocess
import threading
import time
from pathlib import Path

import pytest
from bundle_fixtures import BUNDLE_ID
from guardrails_support import TOGGLE
from test_bundle_off_by_default import ON_BOTH, O, R, World, choice
from test_bundle_review import _age, _break_git, _helper, _lock, _notes

from chock.guardrails import cli
from chock.guardrails.plugin import MEMBERS

RESUMED = "resumed ones included"


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def _seen_both_then_head_rewritten(world: World) -> None:
    world.write("repo", choice(R, O))
    world.commit()
    world.start("s1")
    subprocess.run(["git", "-C", str(world.repo), "symbolic-ref", "HEAD", "refs/heads/none"], check=True)
    (world.repo / TOGGLE).unlink()


def _emptied(note: Path) -> None:
    note.write_text("", encoding="utf-8")


def _empty_list(note: Path) -> None:
    note.write_text("[]", encoding="utf-8")


def _a_folder(note: Path) -> None:
    note.unlink()
    note.mkdir()


def _a_dangling_link(note: Path) -> None:
    note.unlink()
    note.symlink_to(note.with_name("nothing"))


def _state_is_a_file(note: Path) -> None:
    shutil.rmtree(note.parent)
    note.parent.write_text("x", encoding="utf-8")


@pytest.mark.parametrize("damage", [_emptied, _empty_list, _a_folder, _a_dangling_link, _state_is_a_file])
def test_a_damaged_note_leaves_every_member_on_and_says_why(world: World, damage) -> None:
    _seen_both_then_head_rewritten(world)
    (note,) = _notes(world)
    damage(note)
    assert world.on("s1") == ON_BOTH
    assert world.stop_refused("s1")
    assert "session note" in world.start("s1")


def test_a_note_that_cannot_be_written_leaves_every_member_on(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    from chock.guardrails import choice as rules
    from chock.guardrails import memory

    def refuse(*_args: object) -> None:
        raise PermissionError

    monkeypatch.setenv("HOME", str(world.home))
    monkeypatch.setenv("USERPROFILE", str(world.home))
    monkeypatch.setattr(memory.os, "replace", refuse)
    listed = rules.Listing(BUNDLE_ID, (R, O), ())
    on, why = memory.effective(rules.Choice({R}, [], {}, set()), listed, "s1", fresh=False)
    assert on == ON_BOTH and "cannot be written" in why


def _object(repo: Path, spec: str) -> Path:
    oid = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", spec], check=True, capture_output=True, text=True
    ).stdout.strip()
    return repo / ".git/objects" / oid[:2] / oid[2:]


@pytest.mark.parametrize("spec", [f"HEAD:{TOGGLE}", "HEAD:.chock", "HEAD^{tree}", "HEAD"])
@pytest.mark.parametrize("corrupt", [False, True], ids=["removed", "corrupted"])
def test_a_lost_object_is_a_git_error_not_an_absent_file(world: World, spec: str, corrupt: bool) -> None:
    world.write("repo", choice(R, O))
    world.commit()
    lost = _object(world.repo, spec)
    lost.chmod(0o644)
    if corrupt:
        lost.write_bytes(b"not a git object")
    else:
        lost.unlink()
    (world.repo / TOGGLE).unlink()
    assert world.on("s1") == ON_BOTH


def test_only_one_writer_takes_over_a_stale_lock(tmp_path: Path) -> None:
    from chock.guardrails.choice import locked

    state, inside, most = tmp_path / ".chock/state", [], [0]

    def take(gate: threading.Barrier) -> None:
        gate.wait()
        try:
            with locked(state):
                inside.append(1)
                most[0] = max(most[0], len(inside))
                time.sleep(0.001)
                inside.pop()
        except OSError:
            pass

    state.mkdir(parents=True)
    for _ in range(150):
        lock = state / "guardrails-add.lock"
        lock.write_text("", encoding="utf-8")
        _age(lock, 1)
        gate = threading.Barrier(6)
        threads = [threading.Thread(target=take, args=(gate,)) for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    assert most[0] == 1


def test_a_lock_dated_in_the_future_is_stale(world: World) -> None:
    _age(_lock(world), -1)
    assert _helper(world, R).returncode == 0


def test_an_off_says_that_started_sessions_keep_the_member(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("HOME", str(world.home))
    monkeypatch.setenv("USERPROFILE", str(world.home))
    monkeypatch.chdir(world.repo)
    shutil.copytree(world.plugin, world.home / ".chock/marketplace/claude-code/claude" / BUNDLE_ID)
    marker = world.home / ".chock/marketplace/claude-code/claude" / BUNDLE_ID / "chock.selection.json"
    marker.write_text('{"client": "claude-code", "policies": []}', encoding="utf-8")
    assert cli.main(["off", R, "--bundle", BUNDLE_ID, "--scope", "user"]) == 0
    assert RESUMED in capsys.readouterr().out


def test_the_turn_end_and_the_session_start_say_what_memory_holds(world: World) -> None:
    world.write("user", choice(R))
    world.start("s1")
    world.write("user", choice())
    assert RESUMED in world.stop_message("s1")
    assert f"only because this session saw it on earlier: {R}" in world.start("s1", source="resume")


def test_a_start_without_a_session_id_leaves_nothing_for_another_repository(world: World, tmp_path: Path) -> None:
    world.write("repo", choice(R, O))
    world.start("")
    (world.repo / TOGGLE).unlink()
    world.start("")
    assert world.on("") == set()


def test_a_long_session_id_outside_ascii_is_still_remembered(world: World) -> None:
    session = "é" * 128
    world.write("user", choice(R, O))
    world.start(session)
    world.write("user", choice())
    assert world.on(session) == ON_BOTH


def test_the_helper_writes_nothing_when_it_cannot_read_what_is_committed(world: World) -> None:
    world.write("repo", choice(R))
    world.commit()
    (world.repo / TOGGLE).unlink()
    _break_git(world.repo)
    done = _helper(world, O, "--scope", "repo")
    assert done.returncode == 1 and not (world.repo / TOGGLE).exists()


def test_the_helper_keeps_the_mode_of_the_file_it_replaces(world: World) -> None:
    path = world.write("user", choice(O))
    path.chmod(0o400)
    assert _helper(world, R).returncode == 0
    assert stat.S_IMODE(path.stat().st_mode) == 0o400


# --- a member list without `default` keeps the older turn-end refusals ---


def _older_rules(world: World) -> None:
    listing = world.plugin / MEMBERS
    listing.write_text(listing.read_text(encoding="utf-8").replace('"default": "off",', ""), encoding="utf-8")


@pytest.mark.parametrize("text", [choice(off=(R,)), "{half"], ids=["unrecorded-off", "invalid"])
def test_older_rules_refuse_a_turn_end_over_a_file_nobody_vouched_for(world: World, text: str) -> None:
    _older_rules(world)
    world.write("user", text)
    assert world.stop_refused("s1")


@pytest.mark.parametrize("recorded", [True, False], ids=["looser", "unrecorded"])
def test_older_rules_refuse_a_deletion_that_hands_control_to_the_personal_file(world: World, recorded: bool) -> None:
    _older_rules(world)
    cli.record(world.write("repo", choice()))
    user = world.write("user", choice(off=(R,)) if recorded else choice())
    if recorded:
        cli.record(user)
    assert not recorded or not world.stop_refused("s0")
    (world.repo / TOGGLE).unlink()
    assert world.stop_refused("s1")
