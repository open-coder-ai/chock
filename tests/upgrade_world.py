"""A plugin put in place by `chock install`, so a second install replaces the first: shared by the upgrade tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from bundle_fixtures import BUNDLE_ID, hook_commands, make_members, project
from test_bundle_off_by_default import Driven, O, R

from chock.guardrails import cli
from chock.guardrails.plugin import MEMBERS
from chock.install import cli as install_cli
from chock.install import package, place, upgrade

CLIENT = "claude-code"


class Rebuilt(Driven):
    """A world whose plugin is put there by `chock install`."""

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
        self.name = BUNDLE_ID
        self.dest = place.default_dest(CLIENT)
        self.plugin = place.plugin_dir(CLIENT, self.dest, BUNDLE_ID)

    def install(self) -> list[str]:
        entry = {"from": "catalog", "version": "0.0.1", "sha256": "a" * 64}
        chosen = {
            "schema": 2,
            "client": CLIENT,
            "bundle": {"name": self.name, "version": "0.1.0"},
            "catalog": {"source": "s", "ref": "b" * 40},
            "policies": [{**entry, "id": m.id} for m in self.members],
        }
        _labels, lines = install_cli.install(chosen, self.dest, install_cli.Options([]))
        hooks = next(self.plugin.rglob("hooks.json"))
        self.commands = hook_commands(json.loads(hooks.read_text(encoding="utf-8")))
        return lines

    def as_1_4(self, *ids: str) -> None:
        """The build as chock 1.4 left it, holding `ids`: a marker and a list that say nothing about a default."""
        ids = ids or (R, O)
        rows = [{"id": i, "label": "x"} for i in ids]
        (self.plugin / MEMBERS).write_text(json.dumps({"bundle": self.name, "members": rows}), encoding="utf-8")
        marker = package.read_marker(self.plugin)
        for key in (upgrade.DEFAULT_KEY, "upgraded"):
            marker["marker"].pop(key, None)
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

    def user_entries(self) -> dict[str, str]:
        return json.loads(self.path("user").read_text(encoding="utf-8"))["bundles"][BUNDLE_ID]


def keep() -> int:
    return cli.main(["on", "--keep-current"])
