"""A rebuild over a plugin chock 1.4 built keeps its guards on (D-12): every picked member is on.

`chock install` runs for real over an earlier build at the same place, and the rebuilt plugin's own hooks judge.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from bundle_fixtures import BUNDLE_ID
from test_bundle_off_by_default import ON_BOTH, O, R, choice
from upgrade_world import CLIENT, Rebuilt

from chock.guardrails import cli
from chock.guardrails.plugin import MEMBERS
from chock.install import package, place, selection


@pytest.fixture
def old(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Rebuilt:
    """A 1.4 build in place, not yet rebuilt."""
    world = Rebuilt(tmp_path, monkeypatch)
    world.install()
    world.as_1_4()
    return world


def test_a_rebuild_with_no_choice_file_keeps_every_member_judging(old: Rebuilt) -> None:
    old.install()
    assert old.on("s1") == ON_BOTH
    said = old.start("s2")
    assert "picked" in said and "2 of 2 guardrails on" in said


@pytest.mark.parametrize(
    ("scope", "text", "judging"),
    [
        ("user", choice(R), ON_BOTH),
        ("user", choice(off=(O,)), {R}),
        ("user", choice(R, off=(O,)), {R}),
        ("repo", choice(off=(O,)), {R}),
        ("user", "{half", ON_BOTH),
    ],
    ids=["some-named", "one-off", "one-on-one-off", "committed-repo-off", "invalid"],
)
def test_only_an_off_1_4_honoured_stops_a_member(old: Rebuilt, scope: str, text: str, judging: set) -> None:
    old.recorded(scope, text)
    old.install()
    assert old.on("s1") == judging


def test_an_off_written_by_hand_before_the_rebuild_now_counts_and_is_named(old: Rebuilt) -> None:
    old.write("user", choice(off=(O,)))
    old.install()
    assert old.on("s1") == {R}
    assert f"switched off: {O} ({old.path('user')})" in old.start("s2")


def test_an_uncommitted_repository_off_stops_nothing(old: Rebuilt) -> None:
    cli.record(old.write("repo", choice(off=(O,))))
    old.install()
    assert old.on("s1") == ON_BOTH


def test_a_user_off_beside_a_repository_file_counts_and_is_named(old: Rebuilt) -> None:
    old.recorded("user", choice(off=(O,)))
    old.recorded("repo", choice(R))
    old.install()
    assert old.on("s1") == {R}
    assert f"switched off: {O} ({old.path('user')})" in old.start("s2")


def test_an_on_in_another_file_still_turns_a_member_on(old: Rebuilt) -> None:
    old.recorded("repo", choice(off=(O,)))
    old.write("user", choice(O))
    old.install()
    assert old.on("s1") == ON_BOTH


def test_an_off_made_during_a_session_waits_for_the_next(old: Rebuilt) -> None:
    old.install()
    old.start("s1")
    old.recorded("user", choice(off=(O,)))
    assert old.on("s1") == ON_BOTH
    assert old.on("s2") == {R}


def test_a_member_the_old_build_did_not_have_is_on_because_it_was_picked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = Rebuilt(tmp_path, monkeypatch)
    world.install()
    world.as_1_4(R)
    world.install()
    assert world.on("s1") == ON_BOTH


def test_a_second_rebuild_keeps_the_guards(old: Rebuilt) -> None:
    old.install()
    old.install()
    assert old.on("s1") == ON_BOTH


@pytest.mark.parametrize("text", [None, "{half", "[]", '{"members": [1]}', '{"members": []}'])
def test_an_old_member_list_that_cannot_be_read_keeps_everything(old: Rebuilt, text: str | None) -> None:
    listing = old.plugin / MEMBERS
    listing.unlink()
    if text is not None:
        listing.write_text(text, encoding="utf-8")
    old.install()
    assert old.on("s1") == ON_BOTH


@pytest.mark.parametrize("edit", [{"default": "off"}, {"members": [{"id": R, "label": "x"}]}], ids=["default", "trim"])
def test_an_edited_old_member_list_loses_no_guard(old: Rebuilt, edit: dict) -> None:
    listing = old.plugin / MEMBERS
    listing.write_text(json.dumps({**json.loads(listing.read_text(encoding="utf-8")), **edit}), encoding="utf-8")
    old.install()
    assert old.on("s1") == ON_BOTH


@pytest.mark.parametrize("key", ["marker", "policies", None])
def test_an_old_marker_that_cannot_say_keeps_everything(old: Rebuilt, key: str | None) -> None:
    marker = package.read_marker(old.plugin)
    if key is None:
        old.remark("{half")
    else:
        del marker[key]
        old.remark(json.dumps(marker))
    old.install()
    assert old.on("s1") == ON_BOTH


@pytest.mark.parametrize("left", ["nothing", "empty-folder"])
def test_a_half_replaced_folder_keeps_the_guards(old: Rebuilt, left: str) -> None:
    old.plugin.rename(old.plugin.with_name(f".{BUNDLE_ID}.old-x1"))
    if left == "empty-folder":
        old.plugin.mkdir()
    old.install()
    assert old.on("s1") == ON_BOTH


def test_a_legacy_folder_layout_over_a_1_4_build_keeps_its_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = Rebuilt(tmp_path, monkeypatch)
    world.name = selection.DEFAULT_BUNDLE
    world.plugin = place.plugin_dir(CLIENT, world.dest, world.name)
    world.install()
    world.as_1_4()
    (world.plugin / package.MARKER).rename(world.dest / package.MARKER)
    (world.dest / place.MARKETPLACE_MARKER).unlink()
    world.install()
    listed = json.loads((world.plugin / MEMBERS).read_text(encoding="utf-8"))
    assert listed["picked"] is True


def test_a_fresh_install_and_a_rebuild_over_it_are_on(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world = Rebuilt(tmp_path, monkeypatch)
    for session in ("s1", "s2"):
        world.install()
        assert world.on(session) == ON_BOTH
        assert "1.4" not in world.start(session)
