"""After a rebuild over a 1.4 plugin: switching one off, the helper and the built-in guard."""

from __future__ import annotations

from pathlib import Path

import pytest
from guardrails_support import any_refused, shell, write_call
from test_bundle_off_by_default import ON_BOTH, O, R, choice
from upgrade_world import Rebuilt

from chock.guardrails import add, cli, toggle
from chock.guardrails.plugin import MEMBERS
from chock.install import package


@pytest.fixture
def old(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Rebuilt:
    """A 1.4 build in place, not yet rebuilt."""
    world = Rebuilt(tmp_path, monkeypatch)
    world.install()
    world.as_1_4()
    return world


def test_the_built_in_guard_refuses_an_agent_the_switch_the_marker_and_the_member_list(old: Rebuilt) -> None:
    old.install()
    calls = [shell(old.client, old.repo, f"chock bundle on {R}")]
    for target in (old.plugin / package.MARKER, old.plugin / MEMBERS):
        calls.append(shell(old.client, old.repo, f'rm "{target}"'))
        calls.append(write_call(old.client, old.repo, str(target), "{}"))
    for call in calls:
        assert any_refused(old.commands, old.plugin, old.repo, call, old.home), call


def test_switching_one_off_after_the_rebuild_works(old: Rebuilt) -> None:
    old.install()
    assert cli.main(["off", O, "--scope", "user"]) == 0
    assert old.on("s1") == {R}


def test_a_later_switch_leaves_a_hand_written_off_in_force(old: Rebuilt) -> None:
    old.write("user", choice(off=(O,)))
    old.install()
    assert cli.main(["off", R, "--scope", "user"]) == 0
    assert old.on("s1") == set()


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
    old.write("user", choice(off=(O,)))  # by hand
    old.install()
    assert old.on("s0") != ON_BOTH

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
