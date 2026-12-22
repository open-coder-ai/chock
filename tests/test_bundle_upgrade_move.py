"""After a rebuild over a 1.4 plugin: the person's move to the new rules, status, the helper and the built-in guard."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from guardrails_support import any_refused, shell, write_call
from test_bundle_off_by_default import ON_BOTH, O, R, choice
from upgrade_world import Rebuilt, keep

from chock.guardrails import add, cli, toggle
from chock.guardrails.plugin import MEMBERS
from chock.install import package

DAMAGED = ['{"marker": {"upgraded": "x"}}', "{half", '{"marker": []}']


@pytest.fixture
def old(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Rebuilt:
    """A 1.4 build in place, not yet rebuilt."""
    world = Rebuilt(tmp_path, monkeypatch)
    world.install()
    world.as_1_4()
    return world


@pytest.mark.parametrize("block", DAMAGED)
def test_a_marker_the_hooks_cannot_read_keeps_every_member_on(old: Rebuilt, block: str) -> None:
    old.recorded("user", choice(off=(O,)))
    old.install()
    old.remark(block)
    assert old.on("s1") == ON_BOTH


@pytest.mark.parametrize("block", DAMAGED)
def test_status_agrees_with_the_hooks_on_a_damaged_marker(
    old: Rebuilt, block: str, capsys: pytest.CaptureFixture[str]
) -> None:
    old.recorded("user", choice(off=(O,)))
    old.install()
    old.remark(block)
    assert cli.main(["status"]) == 0
    out = capsys.readouterr().out
    assert re.search(rf"{O} +on ", out) and re.search(rf"{R} +on ", out)
    assert "damaged" in out
    assert keep() == cli.EXIT_USAGE


def test_a_person_moves_to_the_new_rules_and_keeps_what_was_on(
    old: Rebuilt, capsys: pytest.CaptureFixture[str]
) -> None:
    old.recorded("user", choice(off=(O,)))
    old.install()
    assert cli.main(["status"]) == 0
    assert "rebuilt over a 1.4 plugin" in capsys.readouterr().out
    assert keep() == 0
    out = capsys.readouterr().out
    assert out.index(f"on: {R}") < out.index("written to"), "both lists come before the write"
    assert out.index(f"off: {O}") < out.index("written to")
    assert "a repository with its own file" in out
    assert old.marked() is None
    assert old.user_entries() == {R: "on", O: "off"}
    assert old.on("s1") == {R}
    old.path("user").unlink()
    assert old.on("s2") == set(), "from here only what is written counts"
    assert keep() == cli.EXIT_USAGE


def test_a_repository_off_where_the_move_runs_does_not_reach_the_user_file(old: Rebuilt) -> None:
    old.recorded("repo", choice(off=(O,)))
    old.install()
    assert keep() == 0
    assert old.user_entries() == {R: "on", O: "on"}


def test_the_users_recorded_off_stays_when_the_move_runs_in_a_repository_with_a_file(old: Rebuilt) -> None:
    old.recorded("user", choice(off=(O,)))
    old.recorded("repo", choice(R))
    old.install()
    assert keep() == 0
    assert old.user_entries() == {R: "on", O: "off"}


@pytest.mark.parametrize("argv", [["on"], ["on", R, "--keep-current"], ["on", "--keep-current", "--scope", "repo"]])
def test_the_move_takes_no_scope_and_no_policy_id(old: Rebuilt, argv: list[str]) -> None:
    old.install()
    assert cli.main(argv) == cli.EXIT_USAGE
    assert old.marked() == sorted(ON_BOTH)


def test_an_agent_is_refused_the_move(old: Rebuilt, monkeypatch: pytest.MonkeyPatch) -> None:
    old.install()
    monkeypatch.setenv("CLAUDECODE", "1")
    assert keep() == 1
    assert old.marked() == sorted(ON_BOTH)
    assert not old.path("user").exists()


def test_the_built_in_guard_refuses_an_agent_the_move_the_marker_and_the_member_list(old: Rebuilt) -> None:
    old.install()
    calls = [shell(old.client, old.repo, "chock bundle on --keep-current")]
    for target in (old.plugin / package.MARKER, old.plugin / MEMBERS):
        calls.append(shell(old.client, old.repo, f'rm "{target}"'))
        calls.append(write_call(old.client, old.repo, str(target), "{}"))
    for call in calls:
        assert any_refused(old.commands, old.plugin, old.repo, call, old.home), call


def test_switching_one_off_after_the_rebuild_works(old: Rebuilt) -> None:
    old.install()
    assert cli.main(["off", O, "--scope", "user"]) == 0
    assert old.on("s1") == {R}


def test_a_hand_written_off_is_not_vouched_for_by_a_later_switch(old: Rebuilt) -> None:
    old.write("user", choice(off=(O,)))
    old.install()
    assert cli.main(["off", R, "--scope", "user"]) == cli.EXIT_USAGE
    assert old.on("s1") == ON_BOTH


def test_the_add_only_helper_leaves_a_recorded_off_in_force(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world = Rebuilt(tmp_path, monkeypatch)
    world.install()
    world.as_1_4(O)
    world.recorded("user", choice(off=(O,)))
    world.install()
    add.add(add.choice.listing(world.plugin / MEMBERS), [R], "user")
    assert world.on("s1") == {R}


def test_the_helper_of_another_plugin_leaves_a_recorded_off_in_force(old: Rebuilt) -> None:
    old.recorded("user", choice(off=(O,)))
    old.install()
    add.add(add.choice.Listing("other-bundle", ("some-policy",), ()), ["some-policy"], "user")
    assert old.on("s1") == {R}


def test_the_helper_records_only_the_bytes_it_read(old: Rebuilt, monkeypatch: pytest.MonkeyPatch) -> None:
    old.recorded("user", choice(R))
    recorded = old.path("user").read_text(encoding="utf-8")
    old.write("user", choice(off=(O,)))  # by hand: 1.4 never honoured it
    old.install()

    def swapped_back(reader):
        def read(source):
            found = reader(source)
            old.path("user").write_text(recorded, encoding="utf-8")
            return found

        return read

    monkeypatch.setattr(add.ts, "read", swapped_back(add.ts.read))
    monkeypatch.setattr(add.ts, "parse_bytes", swapped_back(add.ts.parse_bytes))
    add.add(add.choice.listing(old.plugin / MEMBERS), [R], "user")
    monkeypatch.undo()
    assert toggle.drift(old.path("user")) is not None
