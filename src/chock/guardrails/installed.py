"""The chock-built plugins found in each client's default folder, and what each one's member list says."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from chock.guardrails import choice
from chock.guardrails.plugin import MEMBERS
from chock.install import package, place

_OLD_BUILD = "label unknown: built by an older chock, re-run chock install"


@dataclass(frozen=True)
class Installed:
    """One chock-built plugin found in a client's default folder."""

    name: str
    client: str
    folder: Path
    members: list[tuple[str, str]]
    #: Its member list says `default: off`; without it, the plugin's own wrapper reads an absent entry as on.
    off_by_default: bool = False
    recommended: frozenset[str] = frozenset()
    #: Members it keeps on as a 1.4 plugin did (`chock install` rebuilt it over one).
    upgraded: tuple[str, ...] = ()
    #: Its install marker cannot say, so its hooks run every member.
    damaged: bool = False


def _upgraded(folder: Path, ids: list[str]) -> tuple[tuple[str, ...], bool]:
    try:
        return choice.carried(folder / choice.MARKER_NAME), False
    except (OSError, ValueError, RecursionError):
        return tuple(ids), True


def _installed_at(folder: Path, client: str, marker: dict) -> Installed:
    try:
        data = json.loads((folder / MEMBERS).read_text(encoding="utf-8"))
        rows = [(str(m["id"]), str(m["label"])) for m in data["members"]]
        marked = frozenset(str(m["id"]) for m in data["members"] if m.get("recommended") is True)
        new = data.get("default") == choice.OFF_BY_DEFAULT
        kept, damaged = _upgraded(folder, [i for i, _ in rows]) if new else ((), False)
        return Installed(folder.name, client, folder, rows, new, marked, kept, damaged)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        rows = [(str(p.get("id")), _OLD_BUILD) for p in marker.get("policies", []) if isinstance(p, dict)]
        return Installed(folder.name, client, folder, rows)


def installed() -> list[Installed]:
    """Every chock-built plugin in each client's own default folder."""
    found = []
    for client_id, data in package.settings()["clients"].items():
        dest = place.default_dest(client_id)
        parent = dest / data["format"] if data["layout"] == place.MARKETPLACE else dest
        if not parent.is_dir():
            continue
        for folder in sorted(p for p in parent.iterdir() if p.is_dir() and not p.name.startswith(".")):
            if not (folder / package.MARKER).is_file():
                continue
            marker = package.read_marker(folder) or {}  # one that cannot be read still names a plugin that runs
            if marker.get("client", client_id) == client_id:
                found.append(_installed_at(folder, client_id, marker))
    return found


def older(bundles: list[Installed]) -> bool:
    """Whether a plugin that reads an absent entry as on may be there: one is, or none is found to tell by."""
    return not bundles or not all(b.off_by_default for b in bundles)


def chosen(item: Installed) -> choice.Choice:
    """What the choice files here turn on for `item`."""
    listed = tuple(i for i, _ in item.members)
    members = choice.Listing(item.name, listed, tuple(sorted(item.recommended)), item.upgraded)
    return choice.chosen([Path.cwd()], members)
