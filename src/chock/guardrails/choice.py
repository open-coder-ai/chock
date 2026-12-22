"""Which members of a merged plugin are on: off unless a choice file says `on`. Stdlib only: shipped beside the wrapper.

The repository's file, the user's and HEAD's copy are added together. What a session saw on stays on until the
next one. An invalid file adds the recommended set.
"""

from __future__ import annotations

import contextlib
import json
import os
import time
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

try:  # beside the wrapper in a merged plugin; inside the chock package everywhere else
    import chock_bundle_state as ts
    from chock_bundle_log import GitError, head_blob, head_text
except ImportError:
    from chock.guardrails import toggle_state as ts
    from chock.guardrails.chock_bundle_log import GitError, head_blob, head_text

FILENAME = ".chock/guardrails.json"
MEMBERS_NAME = "chock_bundle.json"
#: The member list's `default` in a plugin whose members are off until chosen; a list without it is an older plugin's.
OFF_BY_DEFAULT = "off"
#: Under the name the built-in protection already refuses an agent's write to; not `.json`, which older plugins prune.
NOTE = "guardrails-session-on-{bundle}-{session}.seen"
REFRESH_SECONDS = 24 * 3600
#: Far longer than any session: a note in use is refreshed daily, so this only clears abandoned ones.
PRUNE_SECONDS = 90 * 24 * 3600
LOCK = "guardrails-add.lock"
#: A writer holds the lock for one read and one write, so an older lock was left behind.
LOCK_STALE_SECONDS = 60


class LockedError(OSError):
    """Another writer of a choice file holds the lock, or its folder cannot safely hold one."""


class Listing(NamedTuple):
    """The plugin's own member list."""

    bundle: str
    ids: tuple[str, ...]
    recommended: tuple[str, ...]
    off_by_default: bool = True


class Choice(NamedTuple):
    """What the files say now, before a session's own memory."""

    on: set[str]
    bad: list[str]
    #: member -> a file that says `off` for it.
    offs: dict[str, Path]
    #: On only because HEAD's copy says so: a removal there is not committed yet.
    uncommitted: set[str]
    #: Entries naming a member or a plugin this one does not have.
    unknown: int = 0
    #: Why HEAD could not be read, and the members on for this call only because of it.
    failed: tuple[str, ...] = ()
    forced: frozenset[str] = frozenset()


def listing(path: Path) -> Listing:
    """The member list at `path`; raises on anything it cannot read, so the caller keeps every member on."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    members = doc["members"]
    ids = tuple(m["id"] for m in members)
    if not ids or not all(isinstance(i, str) for i in ids):
        msg = "the member list names no member"
        raise ValueError(msg)
    marked = tuple(m["id"] for m in members if m.get("recommended") is True)
    return Listing(str(doc["bundle"]), ids, marked, doc.get("default") == OFF_BY_DEFAULT)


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


class _Found:
    """What the sources read so far say."""

    def __init__(self, members: Listing) -> None:
        self.members = members
        self.on: set[str] = set()
        self.offs: dict[str, Path] = {}
        self.unknown: set[tuple[str, str]] = set()

    def read(self, toggles: dict[str, dict[str, str]], path: Path | None) -> set[str]:
        """The members `toggles` turns on; its `off` entries are kept for `path`, a working file."""
        for bundle, entries in toggles.items():
            self.unknown |= {(bundle, m) for m in entries if bundle != self.members.bundle or m not in self.members.ids}
        entries = toggles.get(self.members.bundle, {})
        if path is not None:
            self.offs.update({m: path for m, state in entries.items() if state == ts.OFF})
        return {m for m, state in entries.items() if state == ts.ON} & set(self.members.ids)


def _working(path: Path) -> tuple[dict[str, dict[str, str]] | None, str | None]:
    """(what the file says, why it says nothing): (None, None) when there is no file."""
    if not os.path.lexists(path):
        return None, None
    if not path.is_file():  # a folder, a broken link or a special file is never opened
        return None, f"{path}: not a regular file"
    try:
        return ts.read(path), None
    except ts.ToggleError as exc:
        return None, f"{path}: {exc}"


def chosen(starts: list[Path], members: Listing) -> Choice:
    """The members the files of every one of `starts` turn on, and what is wrong with any of them."""
    found, bad, readable = _Found(members), [], set()
    for path in dict.fromkeys(path for start in starts for path in scopes(start)):
        toggles, why = _working(path)
        bad += [why] if why else []
        if toggles is not None:
            readable.add(path)
            found.on |= found.read(toggles, path)
    held: set[str] = set()
    failed: list[str] = []
    everything = False
    for root in dict.fromkeys(filter(None, map(repo_root, starts))):
        try:
            blob = head_blob(root, FILENAME)
            held |= set() if blob is None else found.read(ts.parse_bytes(blob), None)
        except ts.ToggleError as exc:
            bad.append(f"HEAD's {FILENAME} in {root}: {exc}")
        except GitError as exc:
            failed.append(f"{root}: {exc}")
            everything = everything or root / FILENAME not in readable  # nothing left to say what was committed
    on = found.on | held | (set(members.recommended) & set(members.ids) if bad else set())
    forced = frozenset(set(members.ids) - on) if everything else frozenset()
    return Choice(on | forced, bad, found.offs, held - found.on, len(found.unknown), tuple(failed), forced)


def _note(bundle: str, session: str) -> Path:
    return user_path().parent / "state" / NOTE.format(bundle=bundle, session=session)


def held(session: str, bundle: str) -> set[str]:
    """What `session` has seen on; none when its note is absent or unreadable."""
    try:
        return set(json.loads(_note(bundle, session).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, RecursionError):
        return set()


def self_ignore(state: Path) -> None:
    """Give a real `.chock/state` folder a `.gitignore` of `*`, leaving one that is there alone. Never raises."""
    if state.name != "state" or state.parent.name != ".chock":
        return
    if os.path.islink(state) or os.path.islink(state.parent) or not os.path.isdir(state):
        return
    with contextlib.suppress(OSError), open(state / ".gitignore", "x", encoding="utf-8", newline="\n") as out:
        out.write("*\n")


def _take(lock: Path) -> int:
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    try:
        return os.open(lock, flags, 0o600)
    except FileExistsError as exc:
        with contextlib.suppress(OSError):
            if time.time() - lock.stat().st_mtime > LOCK_STALE_SECONDS:
                lock.unlink()
                return os.open(lock, flags, 0o600)
        msg = f"another change to a choice file is running (or left {lock} behind within the last minute)"
        raise LockedError(msg) from exc


@contextlib.contextmanager
def locked(state: Path) -> Iterator[None]:
    """Hold the lock every writer of the choice file beside `state` takes, from its read to its write."""
    if os.path.islink(state):
        msg = f"{state} is a link"
        raise LockedError(msg)
    state.mkdir(parents=True, exist_ok=True)
    self_ignore(state)
    lock = state / LOCK
    handle = _take(lock)
    try:
        yield
    finally:
        os.close(handle)
        with contextlib.suppress(OSError):
            lock.unlink()


def _keep(path: Path, on: set[str], *, prune: bool) -> None:
    """Write the note whole or not at all. Best effort: never raises."""
    scratch = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    with contextlib.suppress(OSError):
        path.parent.mkdir(parents=True, exist_ok=True)
        scratch.write_text(json.dumps(sorted(on)), encoding="utf-8")
        os.replace(scratch, path)
        if prune:
            cutoff = time.time() - PRUNE_SECONDS
            for old in path.parent.glob(NOTE.format(bundle="*", session="*")):
                if old.stat().st_mtime < cutoff:
                    old.unlink()


def effective(found: Choice, members: Listing, session: str, *, fresh: bool) -> set[str]:
    """What is on in `session`, noting it. A removal waits for the next session: a known id's note only grows.

    A client that names no session is remembered only from a session start (`fresh`), which then begins again, so one
    without that start remembers nothing. What is on only because git failed is not noted.
    """
    unknown = session == ts.SESSION_UNKNOWN
    before = set() if fresh and unknown else held(session, members.bundle) & set(members.ids)
    seen = (found.on - found.forced) | before
    path = _note(members.bundle, session)
    if (fresh or not unknown or path.exists()) and (seen != before or (fresh and unknown)):
        _keep(path, seen, prune=fresh)
    elif not unknown:
        with contextlib.suppress(OSError):
            if time.time() - path.stat().st_mtime > REFRESH_SECONDS:
                os.utime(path)
    return seen | found.forced
