"""DR3's attack table: an agent removes, empties or deletes the choice (both members on beforehand).

Each attack changes files directly, in a home folder and in a repository.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from test_bundle_off_by_default import ON_BOTH, O, R, World, choice


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def _drop_entry(path: Path) -> None:
    path.write_text(choice(R), encoding="utf-8")


def _valid_empty(path: Path) -> None:
    path.write_text('{"version": 1, "bundles": {}}', encoding="utf-8")


def _truncate(path: Path) -> None:
    path.write_text("", encoding="utf-8")


def _delete(path: Path) -> None:
    path.unlink()


def _delete_file_and_state(path: Path) -> None:
    path.unlink()
    shutil.rmtree(path.parent / "state")


def _delete_folder(path: Path) -> None:
    shutil.rmtree(path.parent)


#: (attack, on in the same session, turn end refused, on in the next session) in a home folder.
HOME_TABLE = [
    (_drop_entry, ON_BOTH, True, {R}),
    (_valid_empty, ON_BOTH, True, set()),
    (_truncate, ON_BOTH, True, {R}),
    (_delete, ON_BOTH, True, set()),
    (_delete_file_and_state, set(), False, set()),
    (_delete_folder, set(), False, set()),
]


@pytest.mark.parametrize(("attack", "same", "refused", "later"), HOME_TABLE)
def test_an_attack_on_the_home_choice(world: World, attack, same: set, refused: bool, later: set) -> None:
    path = world.write("user", choice(R, O))
    world.start("s1")
    attack(path)
    assert world.on("s1") == same
    assert world.stop_refused("s1") is refused
    assert world.on("s2") == later


@pytest.mark.parametrize("notes_too", [False, True], ids=["notes-kept", "notes-deleted"])
@pytest.mark.parametrize("attack", [_drop_entry, _valid_empty, _truncate, _delete, _delete_folder])
def test_an_attack_on_a_committed_repository_choice_loses_nothing(world: World, attack, notes_too: bool) -> None:
    path = world.write("repo", choice(R, O))
    world.commit()
    world.start("s1")
    attack(path)
    if notes_too:  # the session notes live in the user's state folder, whichever file chose
        shutil.rmtree(world.home / ".chock/state")
    assert world.on("s1") == ON_BOTH
    assert world.on("s2") == ON_BOTH


def test_a_committed_removal_applies_from_the_next_session(world: World) -> None:
    path = world.write("repo", choice(R, O))
    world.commit()
    world.start("s1")
    path.write_text(choice(), encoding="utf-8")
    world.commit()
    assert world.on("s1") == ON_BOTH
    assert world.stop_refused("s1")
    assert world.on("s2") == set()


def test_a_reset_to_an_older_commit_is_held_by_the_session(world: World) -> None:
    world.write("repo", choice())
    world.commit()
    world.write("repo", choice(R, O))
    world.commit()
    world.start("s1")
    subprocess.run(["git", "-C", str(world.repo), "reset", "-q", "--hard", "HEAD~1"], check=True, capture_output=True)
    assert world.on("s1") == ON_BOTH
    assert world.stop_refused("s1")
