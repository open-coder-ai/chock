"""What a rebuild replaces: a plugin chock 1.4 built ran every member unless switched off, and keeps doing so."""

from __future__ import annotations

import json
import os
from pathlib import Path

from chock.guardrails import choice
from chock.guardrails.plugin import MEMBERS

NOTE = (
    "this replaces a plugin whose guardrails were on unless switched off (chock 1.4), so they stay that way; "
    "`chock bundle on --keep-current --scope user` moves to the new rules"
)


def _ran(folder: Path, ids: list[str]) -> set[str]:
    """The members the build in `folder` keeps on unless switched off; every one of `ids` when it cannot say."""
    try:
        listed = json.loads((folder / MEMBERS).read_text(encoding="utf-8"))
        if listed.get("default") == choice.OFF_BY_DEFAULT:
            return set(choice.carried(folder / choice.MARKER_NAME))
        return {str(m["id"]) for m in listed["members"]} or set(ids)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return set(ids)


def kept(target: Path, ids: list[str]) -> list[str]:
    """The `upgraded` members of the build about to replace `target`, whose members are `ids`.

    A replacement that stopped half way leaves the earlier plugin beside an absent `target`, so that one is read too.
    """
    folders = [target] if os.path.lexists(target / choice.MARKER_NAME) else target.parent.glob(f".{target.name}.old-*")
    found = [_ran(folder, ids) for folder in folders if os.path.lexists(folder / choice.MARKER_NAME)]
    return sorted(set().union(*found))
