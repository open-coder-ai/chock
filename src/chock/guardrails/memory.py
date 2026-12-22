"""What a session has seen on: a note that only grows. Stdlib only: shipped beside the wrapper.

A note that is there but cannot be read, or that a member cannot be added to, leaves every member on for that call. A
call that names no session is remembered by nothing.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import stat
import time
from pathlib import Path

try:  # beside the wrapper in a merged plugin; inside the chock package everywhere else
    import chock_bundle_choice as choice
    import chock_bundle_state as ts
except ImportError:
    from chock.guardrails import choice
    from chock.guardrails import toggle_state as ts

#: Under the name the built-in protection already refuses an agent's write to; not `.json`, which older plugins prune.
NOTE = "guardrails-session-on-{bundle}-{key}.seen"
_KEY_LENGTH = 32
REFRESH_SECONDS = 24 * 3600
#: Far longer than any session: a note in use is refreshed daily, so this only clears abandoned ones.
PRUNE_SECONDS = 90 * 24 * 3600
_NOTE_BYTES = 1 << 16
#: Neither is on Windows, where a link is refused before the open and there is no FIFO to block on.
_OPEN_FLAGS = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)


class NoteError(OSError):
    """What the session saw cannot be told: not the same as it having seen nothing."""


def note(bundle: str, session: str) -> Path:
    """Where `session`'s note is: named by a digest, so no id is too long or too odd for a file name."""
    key = hashlib.sha256(session.encode("utf-8", "surrogatepass")).hexdigest()[:_KEY_LENGTH]
    return choice.user_path().parent / "state" / NOTE.format(bundle=bundle, key=key)


def _unreadable(path: Path, why: str) -> NoteError:
    return NoteError(f"the session note {path} cannot be read ({why})")


def _read(path: Path) -> bytes:
    """A regular file's bytes, opened without following a link and without waiting for a writer."""
    if os.path.islink(path):
        why = "it is a link"
        raise _unreadable(path, why)
    handle = os.open(path, _OPEN_FLAGS)
    try:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            why = "it is not a regular file"
            raise _unreadable(path, why)
        return os.read(handle, _NOTE_BYTES)
    finally:
        os.close(handle)


def held(session: str, members: choice.Listing) -> set[str]:
    """What `session` has seen on; NoteError when a note or its folder is there and is not what was written."""
    if session == ts.SESSION_UNKNOWN or not os.path.isdir(choice.user_path().parent):
        return set()  # nothing is kept without an id, and no `.chock` folder holds no memory
    path = note(members.bundle, session)
    try:
        found = json.loads(_read(path))
    except FileNotFoundError as exc:
        folder = path.parent
        if not os.path.lexists(path) and (folder.is_dir() or not os.path.lexists(folder)):
            return set()
        why = "its folder is not a folder"
        raise _unreadable(path, why) from exc
    except NoteError:
        raise
    except (OSError, ValueError, RecursionError) as exc:
        raise _unreadable(path, type(exc).__name__) from exc
    # A note is only ever written with members of this plugin in it, so anything else was put there.
    if not (isinstance(found, list) and found and all(isinstance(m, str) and m in members.ids for m in found)):
        why = "it is not a list of this plugin's members"
        raise _unreadable(path, why)
    return set(found)


def _keep(path: Path, on: set[str]) -> None:
    """Write the note whole or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    scratch.write_text(json.dumps(sorted(on)), encoding="utf-8")
    os.replace(scratch, path)


def _age(path: Path) -> float:
    try:
        return time.time() - path.stat().st_mtime
    except OSError:
        return 0.0


def _prune(folder: Path) -> None:
    """Drop abandoned notes, and the scratch files a killed write left."""
    with contextlib.suppress(OSError):
        for old in folder.glob("guardrails-session-on-*"):
            if _age(old) > (REFRESH_SECONDS if old.suffix == ".tmp" else PRUNE_SECONDS):
                old.unlink()


def effective(
    found: choice.Choice, members: choice.Listing, session: str, *, fresh: bool
) -> tuple[set[str], str | None]:
    """(what is on in `session`, why every member is on if the note failed), noting what the files turn on.

    A removal waits for the next session: the note only grows. It is written only to add a member, under the lock, so
    two calls at once lose neither's. What is on only because git failed is not noted.
    """
    if session == ts.SESSION_UNKNOWN:
        return set(found.on), None
    path = note(members.bundle, session)
    try:
        before = held(session, members)
        seen = (found.on - found.forced) | before
        if seen != before:
            with choice.locked(path.parent):
                seen |= held(session, members)
                _keep(path, seen)
        elif _age(path) > REFRESH_SECONDS:
            with contextlib.suppress(OSError):
                os.utime(path)
    except NoteError as exc:
        return set(members.ids), str(exc)
    except OSError as exc:
        return set(members.ids), f"the session note {path} cannot be written ({type(exc).__name__})"
    if fresh:
        _prune(path.parent)
    return seen | found.forced, None
