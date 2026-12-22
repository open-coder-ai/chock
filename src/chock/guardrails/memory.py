"""What a session has seen on: a note that only grows. Stdlib only: shipped beside the wrapper.

A note that is there but cannot be read, or cannot be written, leaves every member on for that call.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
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


class NoteError(OSError):
    """What the session saw cannot be told: not the same as it having seen nothing."""


def note(bundle: str, session: str) -> Path:
    """Where `session`'s note is: named by a digest, so no id is too long or too odd for a file name."""
    key = hashlib.sha256(session.encode("utf-8", "surrogatepass")).hexdigest()[:_KEY_LENGTH]
    return choice.user_path().parent / "state" / NOTE.format(bundle=bundle, key=key)


def _unreadable(where: object) -> NoteError:
    return NoteError(f"the session note cannot be read ({where})")


def held(session: str, bundle: str) -> set[str]:
    """What `session` has seen on; NoteError when a note or its folder is there and cannot be read."""
    path = note(bundle, session)
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        folder = path.parent
        if not os.path.lexists(path) and (folder.is_dir() or not os.path.lexists(folder)):
            return set()
        raise _unreadable(path) from exc
    except (OSError, ValueError, RecursionError) as exc:
        where = f"{path}: {type(exc).__name__}"
        raise _unreadable(where) from exc
    # A note is only ever written with a member in it, so an empty one was emptied.
    if not (isinstance(found, list) and found and all(isinstance(member, str) for member in found)):
        where = f"{path}: it is not a list of members"
        raise _unreadable(where)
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
    with contextlib.suppress(OSError):
        for old in folder.glob(NOTE.format(bundle="*", key="*")):
            if _age(old) > PRUNE_SECONDS:
                old.unlink()


def effective(
    found: choice.Choice, members: choice.Listing, session: str, *, fresh: bool
) -> tuple[set[str], str | None]:
    """(what is on in `session`, why every member is on if the note failed), noting what the files turn on.

    A removal waits for the next session: the note only grows. Calls that name no session share one note, which is not
    refreshed, so it runs out. What is on only because git failed is not noted.
    """
    unknown = session == ts.SESSION_UNKNOWN
    path = note(members.bundle, session)
    try:
        before = held(session, members.bundle) & set(members.ids)
    except NoteError as exc:
        return set(members.ids), str(exc)
    if unknown and _age(path) > PRUNE_SECONDS:
        before = set()
    seen = (found.on - found.forced) | before
    if seen != before:
        try:
            _keep(path, seen)
        except OSError as exc:
            return set(members.ids), f"the session note cannot be written ({path}: {type(exc).__name__})"
    elif not unknown and _age(path) > REFRESH_SECONDS:
        with contextlib.suppress(OSError):
            os.utime(path)
    if fresh:
        _prune(path.parent)
    return seen | found.forced, None
