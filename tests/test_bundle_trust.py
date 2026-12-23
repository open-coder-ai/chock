"""When a session is remembered, what its note may be, and what counts as a git error or a live lock."""

from __future__ import annotations

import os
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
from test_bundle_review import _age, _helper, _notes

from chock.guardrails import choice as rules
from chock.guardrails import cli


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


@pytest.fixture
def at_home(world: World, monkeypatch: pytest.MonkeyPatch) -> World:
    monkeypatch.setenv("HOME", str(world.home))
    monkeypatch.setenv("USERPROFILE", str(world.home))
    monkeypatch.chdir(world.repo)
    return world


# --- 1: without a session id there is no memory ---


def test_a_call_without_a_session_id_keeps_no_note(world: World) -> None:
    world.write("user", choice(R, O))
    said = world.start("")
    assert world.on("") == ON_BOTH
    world.write("user", choice())
    assert world.on("") == set()
    assert not world.stop_refused("")
    assert not _notes(world)
    assert "no session id" in said


def test_an_off_says_a_client_without_a_session_id_drops_it_at_once(
    at_home: World, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = at_home.home / ".chock/marketplace/claude-code/claude" / BUNDLE_ID
    shutil.copytree(at_home.plugin, folder)
    (folder / "chock.selection.json").write_text('{"client": "claude-code", "policies": []}', encoding="utf-8")
    assert cli.main(["off", R, "--bundle", BUNDLE_ID, "--scope", "user"]) == 0
    assert "no session id" in capsys.readouterr().out


# --- 2: the note grows atomically ---


def test_two_calls_at_once_lose_no_member(at_home: World, monkeypatch: pytest.MonkeyPatch) -> None:
    from chock.guardrails import memory

    keep = memory._keep

    def slow(*args: object) -> None:
        time.sleep(0.8)  # longer than a count of tries waits, as on a loaded machine
        keep(*args)

    monkeypatch.setattr(memory, "_keep", slow)
    listed = rules.Listing(BUNDLE_ID, (R, O), ())
    told: dict[str, tuple[set[str], str | None]] = {}

    def call_for(member: str) -> None:
        told[member] = memory.effective(rules.Choice({member}, [], {}, set()), listed, "s1", fresh=False)

    calls = [threading.Thread(target=call_for, args=(m,)) for m in (R, O)]
    for call in calls:
        call.start()
    for call in calls:
        call.join()
    assert {member: why for member, (_, why) in told.items()} == {R: None, O: None}
    assert all(member in on for member, (on, _) in told.items())
    assert memory.effective(rules.Choice(set(), [], {}, set()), listed, "s1", fresh=False)[0] == ON_BOTH


def test_the_lock_gives_up_by_the_clock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A live holder that never lets go: the wait ends after its seconds, however fast each try is."""
    state = tmp_path / "state"
    monkeypatch.setattr(rules, "LOCK_WAIT_SECONDS", 0.6)
    with rules.locked(state):
        started = time.monotonic()
        with pytest.raises(rules.LockedError), rules.locked(state):
            pass
    assert 0.6 <= time.monotonic() - started < 5


# --- 3: a broken ref is a git error ---


def _empty_ref(ref: Path) -> None:
    ref.write_text("", encoding="utf-8")


def _garbage_ref(ref: Path) -> None:
    ref.write_text("not a commit\n", encoding="utf-8")


def _folder_ref(ref: Path) -> None:
    ref.unlink()
    ref.mkdir()


@pytest.mark.parametrize("damage", [_empty_ref, _garbage_ref, _folder_ref])
def test_a_broken_branch_ref_is_a_git_error_not_an_unborn_branch(world: World, damage) -> None:
    world.write("repo", choice(R, O))
    world.commit()
    branch = subprocess.run(
        ["git", "-C", str(world.repo), "symbolic-ref", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()
    damage(world.repo / ".git" / branch)
    (world.repo / TOGGLE).unlink()
    assert world.on("s1") == ON_BOTH
    assert _helper(world, O, "--scope", "repo").returncode == 1
    assert not (world.repo / TOGGLE).exists()


# --- 4: what a note may be ---


def _a_fifo(note: Path) -> None:
    note.unlink()
    os.mkfifo(note)


def _a_link(note: Path) -> None:
    other = note.with_name("elsewhere")
    other.write_bytes(note.read_bytes())
    note.unlink()
    note.symlink_to(other)


def _a_stranger(note: Path) -> None:
    note.write_text('["no-such-member"]', encoding="utf-8")


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no FIFOs here")
@pytest.mark.parametrize("damage", [_a_fifo, _a_link, _a_stranger])
def test_a_note_that_is_not_what_was_written_is_damaged(world: World, damage) -> None:
    world.write("user", choice(R))
    world.start("s1")
    (note,) = _notes(world)
    damage(note)
    world.write("user", choice())
    seen: list[set] = []
    call = threading.Thread(target=lambda: seen.append(world.on("s1")), daemon=True)
    call.start()
    call.join(timeout=30)
    if call.is_alive():  # a hung reader is let go, so the run can end
        os.close(os.open(note, os.O_WRONLY | os.O_NONBLOCK))
        pytest.fail("the hook hung on the note")
    assert seen == [ON_BOTH]


# --- 5: nothing to remember forces nothing ---


@pytest.mark.parametrize("unusable", [".chock", "."], ids=["chock-is-a-file", "home-is-a-file"])
def test_nothing_chosen_forces_nothing_when_no_note_can_be_kept(world: World, unusable: str) -> None:
    broken = world.home / unusable
    if unusable == ".":
        broken.rmdir()
    broken.write_text("x", encoding="utf-8")
    assert world.on("s1") == set()
    assert not world.stop_refused("s1")


def test_a_note_that_cannot_be_written_says_what_to_do_at_the_turn_end(world: World) -> None:
    world.write("repo", choice(R))
    world.commit()
    (world.home / ".chock").write_text("x", encoding="utf-8")
    assert world.on("s1") == ON_BOTH
    said = world.stop_message("s1")
    assert "cannot be written" in said and "every guardrail is on" in said and "delete" in said


# --- 6: the lock's age ---


def test_a_live_holders_lock_is_never_stale(at_home: World) -> None:
    state = at_home.home / ".chock/state"
    with rules.locked(state):
        (held,) = state.glob("guardrails-add.lock*")
        _age(held, 1)
        assert _helper(at_home, R).returncode == 1
    assert _helper(at_home, R).returncode == 0


@pytest.mark.parametrize(("age", "code"), [(61, 1), (-61, 1), (11 * 60, 0), (-11 * 60, 0)])
def test_a_lock_with_no_live_holder_is_stale_after_ten_minutes(world: World, age: int, code: int) -> None:
    state = world.home / ".chock/state"
    state.mkdir(parents=True)
    lock = state / "guardrails-add.lock"
    lock.write_text("", encoding="utf-8")
    then = time.time() - age
    os.utime(lock, (then, then))
    assert _helper(world, R).returncode == code


# --- 7: small ---


def test_leftover_scratch_files_are_pruned_with_the_notes(world: World) -> None:
    world.write("user", choice(R))
    world.start("s1")
    left = world.home / ".chock/state/guardrails-session-on-demo-bundle-x.seen.1.tmp"
    left.write_text("x", encoding="utf-8")
    _age(left, 2)
    world.start("s2")
    assert not left.exists()


def test_chock_bundle_keeps_the_files_mode(at_home: World) -> None:
    path = at_home.write("user", choice(R))
    path.chmod(0o400)
    assert cli.main(["on", O, "--bundle", BUNDLE_ID, "--scope", "user"]) == 0
    assert stat.S_IMODE(path.stat().st_mode) == 0o400


def test_a_tightening_deletion_does_not_stop_chock_bundle_off(at_home: World) -> None:
    assert cli.main(["on", R, "--bundle", BUNDLE_ID, "--scope", "user"]) == 0
    at_home.path("user").unlink()
    assert cli.main(["off", R, "--bundle", BUNDLE_ID, "--scope", "user"]) == 0
