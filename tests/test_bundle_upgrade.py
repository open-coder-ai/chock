"""A rebuild over a plugin chock 1.4 built keeps its guards on (D-12).

`chock install` runs for real over an earlier build at the same place, and the rebuilt plugin's own hooks judge.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from bundle_fixtures import BUNDLE_ID, hook_commands, make_members, project
from guardrails_support import any_refused, shell, write_call
from test_bundle_off_by_default import ON_BOTH, O, R, World, choice

from chock.guardrails import add, cli
from chock.guardrails.plugin import MEMBERS
from chock.install import cli as install_cli
from chock.install import package, place

CLIENT = "claude-code"


class Rebuilt(World):
    """A World whose plugin is put there by `chock install`, so that a second install replaces the first."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        super().__init__(tmp_path)
        for variable in ("HOME", "USERPROFILE"):
            monkeypatch.setenv(variable, str(self.home))
        monkeypatch.chdir(self.repo)
        monkeypatch.setattr(install_cli, "_catalog", lambda *_args: self.catalog)
        monkeypatch.setattr(install_cli, "_members", lambda *_args: self.members)
        self.dest = place.default_dest(CLIENT)
        self.plugin = place.plugin_dir(CLIENT, self.dest, BUNDLE_ID)

    def built(self, tmp_path: Path, recommended: tuple[str, ...]) -> tuple[Path, Path, list[str]]:
        """Nothing is built until `install`."""
        self.catalog = tmp_path / "catalog"
        self.members = make_members(self.catalog)
        return tmp_path, project(tmp_path), []

    def install(self) -> list[str]:
        chosen = {
            "schema": 2,
            "client": CLIENT,
            "bundle": {"name": BUNDLE_ID, "version": "0.1.0"},
            "catalog": {"source": "s", "ref": "b" * 40},
            "policies": [{"from": "catalog", "id": m.id, "version": "0.0.1", "sha256": "a" * 64} for m in self.members],
        }
        _labels, lines = install_cli.install(chosen, self.dest, install_cli.Options([]))
        hooks = next(self.plugin.rglob("hooks.json"))
        self.commands = hook_commands(json.loads(hooks.read_text(encoding="utf-8")))
        return lines

    def as_1_4(self, *ids: str) -> None:
        """The build as chock 1.4 left it: a member list with no `default`, holding `ids`."""
        rows = [{"id": i, "label": "x"} for i in ids or (R, O)]
        (self.plugin / MEMBERS).write_text(json.dumps({"bundle": BUNDLE_ID, "members": rows}), encoding="utf-8")

    def recorded(self, scope: str, text: str) -> None:
        """A choice file as `chock bundle` leaves it, committed in the repository."""
        cli.record(self.write(scope, text))
        if scope == "repo":
            self.commit()

    def marked(self) -> list[str] | None:
        return package.read_marker(self.plugin)["marker"].get("upgraded")


@pytest.fixture
def old(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Rebuilt:
    """A 1.4 build in place, not yet rebuilt."""
    world = Rebuilt(tmp_path, monkeypatch)
    world.install()
    world.as_1_4()
    return world


def test_a_rebuild_with_no_choice_file_keeps_every_member_judging(old: Rebuilt) -> None:
    lines = old.install()
    assert old.on("s1") == ON_BOTH
    assert old.marked() == sorted(ON_BOTH)
    assert any("1.4" in line for line in lines)
    said = old.start("s2")
    assert "rebuilt over a 1.4 plugin" in said and "chock bundle on --keep-current" in said
    assert "2 of 2 guardrails on" in said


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


def test_an_off_no_command_recorded_stops_nothing(old: Rebuilt) -> None:
    old.write("user", choice(off=(O,)))
    old.install()
    assert old.on("s1") == ON_BOTH


def test_an_uncommitted_repository_off_stops_nothing(old: Rebuilt) -> None:
    cli.record(old.write("repo", choice(off=(O,))))
    old.install()
    assert old.on("s1") == ON_BOTH


def test_the_repository_file_governs_so_a_user_off_beside_it_stops_nothing(old: Rebuilt) -> None:
    old.recorded("user", choice(off=(O,)))
    old.recorded("repo", choice(R))
    old.install()
    assert old.on("s1") == ON_BOTH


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


def test_a_member_the_old_build_did_not_have_is_off(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world = Rebuilt(tmp_path, monkeypatch)
    world.install()
    world.as_1_4(R)
    world.install()
    assert world.on("s1") == {R}


def test_a_second_rebuild_keeps_the_guards(old: Rebuilt) -> None:
    old.install()
    old.install()
    assert old.marked() == sorted(ON_BOTH)
    assert old.on("s1") == ON_BOTH


@pytest.mark.parametrize("text", [None, "{half", "[]", '{"members": [1]}', '{"members": []}'])
def test_an_old_member_list_that_cannot_be_read_keeps_everything(old: Rebuilt, text: str | None) -> None:
    listing = old.plugin / MEMBERS
    listing.unlink()
    if text is not None:
        listing.write_text(text, encoding="utf-8")
    old.install()
    assert old.on("s1") == ON_BOTH


@pytest.mark.parametrize("left", ["nothing", "empty-folder"])
def test_a_half_replaced_folder_keeps_the_guards(old: Rebuilt, left: str) -> None:
    old.plugin.rename(old.plugin.with_name(f".{BUNDLE_ID}.old-x1"))
    if left == "empty-folder":
        old.plugin.mkdir()
    old.install()
    assert old.on("s1") == ON_BOTH


@pytest.mark.parametrize("block", ['{"marker": {"upgraded": "x"}}', "{half", '{"marker": []}'])
def test_a_marker_the_hooks_cannot_read_keeps_every_member_on(old: Rebuilt, block: str) -> None:
    old.recorded("user", choice(off=(O,)))
    old.install()
    (old.plugin / package.MARKER).write_text(block, encoding="utf-8")
    assert old.on("s1") == ON_BOTH


def test_a_fresh_install_and_a_rebuild_over_it_are_off_until_chosen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = Rebuilt(tmp_path, monkeypatch)
    for session in ("s1", "s2"):
        lines = world.install()
        assert world.on(session) == set()
        assert world.marked() is None
        assert not any("1.4" in line for line in lines)
        assert "1.4" not in world.start(session)


def keep(*more: str) -> int:
    return cli.main(["on", "--keep-current", *more])


def test_a_person_moves_to_the_new_rules_and_keeps_what_was_on(
    old: Rebuilt, capsys: pytest.CaptureFixture[str]
) -> None:
    old.recorded("user", choice(off=(O,)))
    old.install()
    assert cli.main(["status"]) == 0
    assert "rebuilt over a 1.4 plugin" in capsys.readouterr().out
    assert keep("--scope", "user") == 0
    out = capsys.readouterr().out
    assert out.index(R) < out.index("written to"), "the list comes before the write"
    assert old.marked() is None
    assert json.loads(old.path("user").read_text(encoding="utf-8"))["bundles"][BUNDLE_ID] == {R: "on", O: "off"}
    assert old.on("s1") == {R}
    old.path("user").unlink()
    assert old.on("s2") == set(), "from here only what is written counts"
    assert keep("--scope", "user") == cli.EXIT_USAGE


def test_moving_at_repository_scope_says_what_it_does_not_cover(
    old: Rebuilt, capsys: pytest.CaptureFixture[str]
) -> None:
    old.install()
    assert keep("--scope", "repo") == 0
    assert "Outside this repository" in capsys.readouterr().out
    assert old.on("s1") == ON_BOTH


@pytest.mark.parametrize("argv", [["on", "--keep-current"], ["on"], ["on", R, "--keep-current", "--scope", "user"]])
def test_the_move_needs_a_scope_and_no_policy_id(old: Rebuilt, argv: list[str]) -> None:
    old.install()
    assert cli.main(argv) == cli.EXIT_USAGE
    assert old.marked() == sorted(ON_BOTH)


def test_an_agent_is_refused_the_move(old: Rebuilt, monkeypatch: pytest.MonkeyPatch) -> None:
    old.install()
    monkeypatch.setenv("CLAUDECODE", "1")
    assert keep("--scope", "user") == 1
    assert old.marked() == sorted(ON_BOTH)
    assert not old.path("user").exists()


def test_the_built_in_guard_refuses_an_agent_the_move_and_the_marker(old: Rebuilt) -> None:
    old.install()
    marker = old.plugin / package.MARKER
    for call in (
        shell(old.client, old.repo, "chock bundle on --keep-current --scope user"),
        shell(old.client, old.repo, f'rm "{marker}"'),
        write_call(old.client, old.repo, str(marker), "{}"),
    ):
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
    listed = add.choice.listing(world.plugin / MEMBERS)
    add.add(listed, [R], "user")
    assert world.on("s1") == {R}
