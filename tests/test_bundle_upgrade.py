"""A rebuild over a plugin chock 1.4 built keeps its guards on (D-12).

`chock install` runs for real over an earlier build at the same place, and the rebuilt plugin's own hooks judge.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest
from bundle_fixtures import BUNDLE_ID, hook_commands, make_members, project
from guardrails_support import any_refused, shell, write_call
from test_bundle_off_by_default import ON_BOTH, Driven, O, R, choice

from chock.guardrails import add, cli, toggle
from chock.guardrails.plugin import MEMBERS
from chock.install import cli as install_cli
from chock.install import package, place, selection, upgrade

CLIENT = "claude-code"


class Rebuilt(Driven):
    """A world whose plugin is put there by `chock install`, so that a second install replaces the first."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.client = "claude"
        self.catalog = tmp_path / "catalog"
        self.members = make_members(self.catalog)
        self.repo = project(tmp_path)
        self.commands = []
        self.home = tmp_path / "home"
        self.home.mkdir()
        for variable in ("HOME", "USERPROFILE"):
            monkeypatch.setenv(variable, str(self.home))
        monkeypatch.chdir(self.repo)
        monkeypatch.setattr(install_cli, "_catalog", lambda *_args: self.catalog)
        monkeypatch.setattr(install_cli, "_members", lambda *_args: self.members)
        monkeypatch.setattr(package, "__version__", "1.5.0")
        self.name = BUNDLE_ID
        self.dest = place.default_dest(CLIENT)
        self.plugin = place.plugin_dir(CLIENT, self.dest, BUNDLE_ID)

    def install(self) -> list[str]:
        chosen = {
            "schema": 2,
            "client": CLIENT,
            "bundle": {"name": self.name, "version": "0.1.0"},
            "catalog": {"source": "s", "ref": "b" * 40},
            "policies": [{"from": "catalog", "id": m.id, "version": "0.0.1", "sha256": "a" * 64} for m in self.members],
        }
        _labels, lines = install_cli.install(chosen, self.dest, install_cli.Options([]))
        hooks = next(self.plugin.rglob("hooks.json"))
        self.commands = hook_commands(json.loads(hooks.read_text(encoding="utf-8")))
        return lines

    def as_1_4(self, *ids: str) -> None:
        """The build as chock 1.4 left it, holding `ids`: its marker's engine and policies, a list with no `default`."""
        ids = ids or (R, O)
        rows = [{"id": i, "label": "x"} for i in ids]
        (self.plugin / MEMBERS).write_text(json.dumps({"bundle": self.name, "members": rows}), encoding="utf-8")
        marker = package.read_marker(self.plugin)
        marker["marker"]["engine"]["version"] = "1.4.0"
        marker["marker"].pop("upgraded", None)
        marker["policies"] = [p for p in marker["policies"] if p["id"] in ids]
        self.remark(json.dumps(marker))

    def remark(self, text: str) -> None:
        (self.plugin / package.MARKER).write_text(text, encoding="utf-8")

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


DAMAGED = ['{"marker": {"upgraded": "x"}}', "{half", '{"marker": []}']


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


@pytest.mark.parametrize("edit", [{"default": "off"}, {"members": [{"id": R, "label": "x"}]}], ids=["default", "trim"])
def test_an_edited_old_member_list_loses_no_guard(old: Rebuilt, edit: dict) -> None:
    listing = old.plugin / MEMBERS
    listing.write_text(json.dumps({**json.loads(listing.read_text(encoding="utf-8")), **edit}), encoding="utf-8")
    old.install()
    assert old.on("s1") == ON_BOTH


@pytest.mark.parametrize("key", ["marker", "engine", "version", "policies", None])
def test_an_old_marker_that_cannot_say_keeps_everything(old: Rebuilt, key: str | None) -> None:
    marker = package.read_marker(old.plugin)
    if key is None:
        old.remark("{half")
    else:
        holder = {"engine": marker["marker"], "version": marker["marker"]["engine"]}.get(key, marker)
        del holder[key]
        old.remark(json.dumps(marker))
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
    assert world.marked() == sorted(ON_BOTH)


def test_a_fresh_install_writes_the_same_files_as_without_the_upgrade_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = Rebuilt(tmp_path, monkeypatch)

    def built() -> dict[str, bytes]:
        world.install()
        files = {p.relative_to(world.dest).as_posix(): p.read_bytes() for p in world.dest.rglob("*") if p.is_file()}
        shutil.rmtree(world.dest)
        return files

    checked = built()
    monkeypatch.setattr(upgrade, "kept", lambda *_args: [])
    assert built() == checked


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


def keep() -> int:
    return cli.main(["on", "--keep-current"])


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
    assert user_entries(old) == {R: "on", O: "off"}
    assert old.on("s1") == {R}
    old.path("user").unlink()
    assert old.on("s2") == set(), "from here only what is written counts"
    assert keep() == cli.EXIT_USAGE


def user_entries(world: Rebuilt) -> dict[str, str]:
    return json.loads(world.path("user").read_text(encoding="utf-8"))["bundles"][BUNDLE_ID]


def test_a_repository_off_where_the_move_runs_does_not_reach_the_user_file(old: Rebuilt) -> None:
    old.recorded("repo", choice(off=(O,)))
    old.install()
    assert keep() == 0
    assert user_entries(old) == {R: "on", O: "on"}


def test_the_users_recorded_off_stays_when_the_move_runs_in_a_repository_with_a_file(old: Rebuilt) -> None:
    old.recorded("user", choice(off=(O,)))
    old.recorded("repo", choice(R))
    old.install()
    assert keep() == 0
    assert user_entries(old) == {R: "on", O: "off"}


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
    listed = add.choice.listing(world.plugin / MEMBERS)
    add.add(listed, [R], "user")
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
