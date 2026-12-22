"""What a rebuild replaces: a plugin chock 1.4 built ran every member unless switched off, and keeps doing so."""

from __future__ import annotations

import json
import os
from pathlib import Path

from chock.guardrails import choice

NOTE = (
    "this replaces a plugin whose guardrails were on unless switched off (chock 1.4), so they stay that way; "
    "`chock bundle on --keep-current` moves to the new rules"
)
#: The first engine whose plugins ship every member off.
_OFF_BY_DEFAULT_SINCE = (1, 5)


def _ran(marker: Path, ids: list[str]) -> set[str]:
    """What the build with this install marker keeps on unless switched off; every one of `ids` when it cannot say.

    Only the marker is read: 1.4's own guard protected it, not the member list beside it.
    """
    try:
        record = json.loads(marker.read_text(encoding="utf-8"))
        major, minor = record["marker"]["engine"]["version"].split(".")[:2]
        if (int(major), int(minor)) < _OFF_BY_DEFAULT_SINCE:
            return {str(p["id"]) for p in record["policies"]} or set(ids)
        return set(choice.carried(marker))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return set(ids)


def kept(target: Path, ids: list[str]) -> list[str]:
    """The `upgraded` members of the build about to replace `target`, whose members are `ids`.

    A replacement that stopped half way leaves the earlier plugin beside an absent `target`, so that one is read too.
    """
    folders = [target] if os.path.lexists(target / choice.MARKER_NAME) else target.parent.glob(f".{target.name}.old-*")
    markers = [folder / choice.MARKER_NAME for folder in folders]
    return sorted(set().union(*(_ran(marker, ids) for marker in markers if os.path.lexists(marker))))
