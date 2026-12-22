"""`chock bundle on --keep-current`: move a plugin rebuilt over a 1.4 one to the new rules. A person's command."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from chock.guardrails import choice, toggle
from chock.guardrails.installed import Installed, installed
from chock.guardrails.writer import atomic, current, refuse_unvouched, write


def _say(line: str) -> None:
    sys.stdout.write(f"{line}\n")


def _recorded_offs(path: Path) -> dict[str, set[str]]:
    """{bundle: members} the file switches off as 1.4 honoured it: valid, and as `chock bundle` last wrote it."""
    if not path.is_file() or toggle.drift(path):
        return {}
    try:
        return {b: {m for m, s in ms.items() if s == toggle.OFF} for b, ms in toggle.read(path).items()}
    except toggle.ToggleError:
        return {}


def _upgraded_plugins(bundle: str | None) -> list[Installed]:
    found = [b for b in installed() if b.upgraded and bundle in (None, b.name)]
    if not found:
        msg = "no installed chock bundle was rebuilt over a 1.4 plugin, so there is nothing to move"
        raise SystemExit(msg)
    for item in found:
        if item.damaged:
            why = "the install marker is damaged, so every guardrail stays on; run `chock install` again"
            msg = f"{item.folder}: {why}"
            raise SystemExit(msg)
    return found


def keep_current(bundle: str | None) -> int:
    """Write the user's own file, whatever the current folder is, then forget each plugin was 1.4.

    `on` for every member it kept on, except those that file itself switches off.
    """
    found = _upgraded_plugins(bundle)
    path = toggle.user_path()
    offs = _recorded_offs(path)
    members: dict[str, set[str]] = {}
    for item in found:
        members.setdefault(item.name, set()).update({i for i, _ in item.members} & set(item.upgraded))
    keeping = {name: ids - offs.get(name, set()) for name, ids in members.items()}
    for name, ids in keeping.items():
        _say(f"{name}: to be written as on: {', '.join(sorted(ids)) or '(none)'}")
        _say(f"{name}: left off: {', '.join(sorted(members[name] - ids)) or '(none)'}")
    _say("Note: a repository with its own file may need the kept-off guards named there.")
    refuse_unvouched(path)
    try:
        with choice.locked(path.parent / "state"):
            toggles = current(path, None)
            for name, ids in keeping.items():
                toggles.setdefault(name, {}).update(dict.fromkeys(sorted(ids), toggle.ON))
            write(path, toggles)
    except choice.LockedError as exc:
        raise SystemExit(str(exc)) from exc
    _say(f"written to {path}.")
    for item in found:  # only now: a write that failed leaves every guardrail where it was
        marker = item.folder / choice.MARKER_NAME
        record_of = json.loads(marker.read_text(encoding="utf-8"))
        del record_of["marker"]["upgraded"]
        atomic(marker, json.dumps(record_of, indent=2, sort_keys=True) + "\n")
        _say(f"{item.folder}: from now on only what a choice file says is on.")
    _say("A client that keeps its own copy of the plugin keeps the earlier guardrails on until it updates that copy.")
    return 0
