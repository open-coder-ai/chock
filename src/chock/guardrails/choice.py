"""Which members of a merged plugin are on: off unless a choice file says `on`. Stdlib only: shipped beside the wrapper.

The repository's file, the user's and HEAD's copy are added together. What a session saw on stays on until the
next one. An invalid file adds the recommended set.
"""

from __future__ import annotations

import contextlib
import json
import os
import time
from pathlib import Path
from typing import NamedTuple

try:  # beside the wrapper in a merged plugin; inside the chock package everywhere else
    import chock_bundle_state as ts
    from chock_bundle_log import head_text
except ImportError:
    from chock.guardrails import toggle_state as ts
    from chock.guardrails.chock_bundle_log import head_text

FILENAME = ".chock/guardrails.json"
MEMBERS_NAME = "chock_bundle.json"
#: The member list's `default` in a plugin whose members are off until chosen; a list without it is an older plugin's.
OFF_BY_DEFAULT = "off"
#: Under the name the built-in protection already refuses an agent's write to.
NOTE = "guardrails-session-on-{bundle}-{session}.json"
PRUNE_SECONDS = 7 * 24 * 3600


class Listing(NamedTuple):
    """The plugin's own member list."""

    bundle: str
    ids: tuple[str, ...]
    recommended: tuple[str, ...]


class Choice(NamedTuple):
    """What the files say now, before a session's own memory."""

    on: set[str]
    bad: list[str]
    #: member -> a file that says `off` for it.
    offs: dict[str, Path]
    #: On only because HEAD's copy says so: a removal there is not committed yet.
    uncommitted: set[str]


def listing(path: Path) -> Listing:
    """The member list at `path`; raises on anything it cannot read, so the caller keeps every member on."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    members = doc["members"]
    ids = tuple(m["id"] for m in members)
    if not ids or not all(isinstance(i, str) for i in ids):
        msg = "the member list names no member"
        raise ValueError(msg)
    return Listing(str(doc["bundle"]), ids, tuple(m["id"] for m in members if m.get("recommended") is True))


def user_path() -> Path:
    """The user-scope choice file."""
    return Path.home() / FILENAME


def repo_root(start: Path) -> Path | None:
    """The repository `start` is in: the nearest folder holding `.git`, or None outside one."""
    here = Path(start).absolute()
    return next((folder for folder in (here, *here.parents) if (folder / ".git").exists()), None)


def scopes(start: Path) -> list[Path]:
    """Every choice file that counts for work at `start`: the repository's, then the user's."""
    root = repo_root(start)
    return [*([root / FILENAME] if root else []), user_path()]


def committed(root: Path) -> dict[str, dict[str, str]]:
    """The choices HEAD holds for the repository at `root`; none when HEAD has no valid copy or git fails."""
    try:
        return ts.parse(head_text(root, FILENAME) or "")
    except ts.ToggleError:
        return {}


def _ids(toggles: dict[str, dict[str, str]], bundle: str, state: str) -> set[str]:
    return {member for member, found in toggles.get(bundle, {}).items() if found == state}


def chosen(starts: list[Path], members: Listing) -> Choice:
    """The members the files of every one of `starts` turn on, and what is wrong with any of them."""
    on: set[str] = set()
    held: set[str] = set()
    bad: list[str] = []
    offs: dict[str, Path] = {}
    for path in dict.fromkeys(path for start in starts for path in scopes(start)):
        if not os.path.lexists(path):
            continue
        if not path.is_file():  # a folder, a broken link or a special file is never opened
            bad.append(f"{path}: not a regular file")
            continue
        try:
            toggles = ts.read(path)
        except ts.ToggleError as exc:
            bad.append(f"{path}: {exc}")
            continue
        on |= _ids(toggles, members.bundle, ts.ON)
        offs.update(dict.fromkeys(_ids(toggles, members.bundle, ts.OFF), path))
    for root in dict.fromkeys(filter(None, map(repo_root, starts))):
        text = head_text(root, FILENAME)
        if text is None:
            continue
        try:
            held |= _ids(ts.parse(text), members.bundle, ts.ON)
        except ts.ToggleError as exc:
            bad.append(f"HEAD's {FILENAME} in {root}: {exc}")
    uncommitted = (held - on) & set(members.ids)
    on |= held
    if bad:
        on |= set(members.recommended)
    return Choice(on & set(members.ids), bad, offs, uncommitted)


def self_ignore(state: Path) -> None:
    """Give a real `.chock/state` folder a `.gitignore` of `*`, leaving one that is there alone. Never raises."""
    if state.name != "state" or state.parent.name != ".chock":
        return
    if os.path.islink(state) or os.path.islink(state.parent) or not os.path.isdir(state):
        return
    with contextlib.suppress(OSError), open(state / ".gitignore", "x", encoding="utf-8", newline="\n") as out:
        out.write("*\n")


def _note(bundle: str, session: str) -> Path:
    return user_path().parent / "state" / NOTE.format(bundle=bundle, session=session)


def held(session: str, bundle: str) -> set[str]:
    """What `session` has seen on; none when its note is absent or unreadable."""
    try:
        return set(json.loads(_note(bundle, session).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return set()


def _keep(path: Path, on: set[str], *, prune: bool) -> None:
    """Write the note whole or not at all. Best effort: never raises."""
    scratch = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    with contextlib.suppress(OSError):
        path.parent.mkdir(parents=True, exist_ok=True)
        scratch.write_text(json.dumps(sorted(on)), encoding="utf-8")
        os.replace(scratch, path)
        if prune:
            cutoff = time.time() - PRUNE_SECONDS
            for old in path.parent.glob("guardrails-session-*.json"):
                if old.stat().st_mtime < cutoff:
                    old.unlink()


def effective(starts: list[Path], members: Listing, session: str, *, fresh: bool) -> tuple[set[str], Choice]:
    """(what is on in `session`, what the files say). A removal waits for the next session (`fresh`).

    A client that names no session is remembered only from a session start, so one without that start remembers nothing.
    """
    found = chosen(starts, members)
    before = set() if fresh else held(session, members.bundle) & set(members.ids)
    on = found.on | before
    path = _note(members.bundle, session)
    if fresh or ((session != ts.SESSION_UNKNOWN or path.exists()) and on != before):
        _keep(path, on, prune=fresh)
    return on, found
