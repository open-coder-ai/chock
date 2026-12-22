"""Which commands would delete or move a protected path or a folder that holds one (stdlib only)."""

from __future__ import annotations

import fnmatch
import re

from .shell import segments, split_redirects, unwrapped
from .targets import BASENAMES, EVERYTHING, MENTION, Place

#: Commands that remove or move what they name.
DELETERS = frozenset(
    {"rm", "rmdir", "rd", "del", "erase", "unlink", "shred", "remove-item", "ri", "mv", "move", "move-item",
     "ren", "rename", "rename-item", "trash", "trash-put"}
)  # fmt: skip
_MOVERS = frozenset({"mv", "move", "move-item", "ren", "rename", "rename-item", "trash", "trash-put"})
CHANGE_FOLDER = frozenset({"cd", "chdir", "pushd", "set-location", "sl"})
INTERPRETERS = frozenset({"python", "python3", "py", "node", "perl", "ruby", "php"})
_RECURSIVE = re.compile(r"-[a-z]*r[a-z]*|--recursive|-recurse|/s", re.IGNORECASE)
_CMD_FLAG = re.compile(r"/[a-z]", re.IGNORECASE)
_DELETE_CALL = re.compile(
    r"rmtree|rmsync|rmdir|removedirs|unlink|\brm_\w+|remove_(?:dir|entry)|delete\b"
    r"|\b(?:remove|rename|replace|move)\w*\s*\(",
    re.IGNORECASE,
)
_TREE_CALL = re.compile(r"rmtree|rmsync|\brm_r|remove_(?:dir|entry)|::delete", re.IGNORECASE)
#: Quoted literals, each quote kind read on its own so that one nested in the other is found.
_LITERALS = (re.compile(r"'([^'\n]*)'"), re.compile(r'"([^"\n]*)"'))


def literals(command: str) -> list[str]:
    return [text for pattern in _LITERALS for text in pattern.findall(command)]


def change_of(words: tuple[str, ...]) -> str | None:
    """The folder a `cd` segment names ("" for a bare one), or None when the segment is not a `cd`."""
    name, args, _ = unwrapped(words)
    if name not in CHANGE_FOLDER:
        return None
    return next((a for a in args if not a.startswith("-")), "")


def _unknown(word: str, place: Place) -> bool:
    expanded = place.expand(word)
    return "$" in expanded or "`" in expanded


def _target_refused(word: str, place: Place, *, tree: bool, mention: bool) -> bool:
    """Whether deleting `word` can take a protected path with it; `tree` for a recursive delete or a move."""
    if place.kind(word):
        return True
    if mention and _unknown(word, place):
        return True
    head, slash, tail = place.expand(word).rstrip("/").rpartition("/")
    everything = tail in EVERYTHING
    if everything:
        word = head or ("/" if slash else ".")
    if place.here is None:
        return everything or tail in BASENAMES
    return bool(everything and place.kind(word)) or (tree and place.holds(word))


def _targets(args: list[str]) -> list[str]:
    plain, _ = split_redirects(args)
    found = []
    for arg in plain:
        _, joined, value = arg.partition(":")
        if arg.startswith("-"):
            found += [value] if joined and value else []
        elif not _CMD_FLAG.fullmatch(arg):
            found.append(arg)
    return found


def _find_refused(args: list[str], place: Place) -> bool:
    """`find ... -delete` or `-exec rm`: from a protected folder, or from a parent with a name that can match."""
    if not ("-delete" in args or any(a.rsplit("/", 1)[-1] in DELETERS for a in args)):
        return False
    starts = []
    for arg in args:
        if arg.startswith(("-", "(", "!")):
            break
        starts.append(arg)
    names = [args[i + 1].lower() for i, a in enumerate(args[:-1]) if a in ("-name", "-iname")]
    matching = not names or any(fnmatch.fnmatchcase(b, n) for n in names for b in BASENAMES)
    return any(place.kind(s) or (matching and place.holds(s)) for s in starts or ["."])


def _segment_refused(words: tuple[str, ...], place: Place, *, mention: bool) -> bool:
    name, args, fed = unwrapped(words)
    if name == "git" and args[:1] == ["rm"]:
        name, args = "rm", args[1:]
    if name == "gio" and args[:1] == ["trash"]:
        name, args = "trash", args[1:]
    if name == "find":
        return _find_refused(args, place)
    if name not in DELETERS:
        return False
    targets = _targets(args)
    if name in ("mv", "move", "move-item") and len(targets) > 1:
        targets = targets[:-1]
    if fed or not targets:
        return mention
    tree = name in _MOVERS or any(_RECURSIVE.fullmatch(a) for a in args)
    return any(_target_refused(t, place, tree=tree, mention=mention) for t in targets)


def _code_refused(command: str, place: Place) -> bool:
    """An interpreter's or a .NET call that deletes or moves, with a quoted protected path."""
    if not _DELETE_CALL.search(command):
        return False
    if not ("::" in command or any(unwrapped(s)[0] in INTERPRETERS for s in segments(command))):
        return False
    found = literals(command)
    if {".chock", "state"} <= {t.lower() for t in found} or any(place.kind(t) for t in found):
        return True
    return bool(_TREE_CALL.search(command)) and any(t and " " not in t and place.holds(t) for t in found)


def refused(command: str, place: Place) -> bool:
    """Whether a reading of the line deletes or moves what is protected, following `cd` along the line."""
    if _code_refused(command, place):
        return True
    mention = bool(MENTION.search(command))
    for words in segments(command):
        change = change_of(words)
        if change is not None:
            place = place.moved(change)
        elif _segment_refused(words, place, mention=mention):
            return True
    return False
