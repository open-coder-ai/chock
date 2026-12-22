"""Everything under a state folder, permissions on the settings, and names the text cannot finish (stdlib only)."""

from __future__ import annotations

import re

from .reads import copies_out, is_read
from .shell import segments, split_redirects, unwrapped
from .switch import is_interpreter, literals
from .where import FOLDER, Place, in_state, settings_folder

_PERMISSIONS = frozenset({"chmod", "chown", "chgrp", "chattr", "icacls", "setfacl", "attrib", "takeown"})
_UNFINISHED = re.compile(r"[$`*?\[]")
#: What a session's note ends in; after an unknown folder change such a word may be one.
_NOTE = ".seen"


def _under_state(word: str, place: Place) -> bool:
    return any(in_state(path) for path in place.paths(word))


def _unfinished(word: str, place: Place) -> bool:
    """Whether a word starts inside a `.chock` folder and ends in something the text cannot resolve."""
    for path in place.paths(word):
        parts = path.lower().split("/")
        if FOLDER in parts[:-1] and _UNFINISHED.search(parts[-1]):
            return True
    return False


def _settings(word: str, place: Place) -> bool:
    """Whether a word names a settings folder, a settings file or anything under a state folder."""
    for path in place.paths(word):
        parts = path.lower().split("/")
        if settings_folder(path) or in_state(path) or (FOLDER in parts and parts[-1].startswith("guardrails")):
            return True
    return False


def _written(words: tuple[str, ...], place: Place) -> list[str]:
    """The words of a segment that it may write: redirections always, arguments unless it only reads or copies out."""
    redirected = split_redirects(words)[1]
    if is_read(words) or copies_out(words, place):
        return redirected
    return [*split_redirects(unwrapped(words)[1])[0], *redirected]


def _segment_refused(words: tuple[str, ...], place: Place) -> bool:
    name, args, _ = unwrapped(words)
    if name in _PERMISSIONS:
        return any(_settings(a, place) for a in args if not a.startswith("-"))
    if name == "find" and not is_read(words):
        return any(_under_state(a, place) or a.rstrip("/").endswith(f"{FOLDER}/state") for a in args)
    written = [w for w in _written(words, place) if not w.startswith("-")]
    if place.here is None and any(w.lower().endswith(_NOTE) for w in written):
        return True
    return any(_under_state(w, place) or _unfinished(w, place) for w in written)


def _loops_over_state(words: tuple[str, ...], place: Place) -> bool:
    return words[:1] == ("for",) and any(_under_state(w, place) for w in words[3:])


def _code_writes_state(command: str, place: Place) -> bool:
    """Interpreter code, other than a plain read, that quotes a path under a state folder."""
    lines = segments(command)
    if not any(is_interpreter(unwrapped(s)[0]) and not is_read(s) for s in lines):
        return False
    return any(t and _under_state(t, place) for t in literals(command))


def refused(command: str, place: Place) -> bool:
    """Whether a reading of the line writes, empties, removes or locks what is under a state folder."""
    if _code_writes_state(command, place):
        return True
    looping = False
    for words in segments(command):
        here = place.within(words)
        if _segment_refused(words, here):
            return True
        if looping and (split_redirects(words)[1] or not is_read(words)):
            return True
        looping = looping or _loops_over_state(words, here)
        place = place.after(words)
    return False
