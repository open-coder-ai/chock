"""The one exception to the floor, for a simple line only: pure readers, and deletes of what lies elsewhere."""

from __future__ import annotations

import fnmatch
import os
import re
import shlex
from pathlib import Path

from .words import FOLDER, GLOB, MENTION, holds, in_plugin

#: A line with any of these is not simple: expansion, redirection, grouping, comments, a second line, `=word`.
_NOT_SIMPLE = re.compile(r"[$`<>(){}\n\r#]|(?:^|\s)=")
_READERS = frozenset(
    {"cat", "head", "tail", "less", "wc", "grep", "egrep", "fgrep", "ls", "stat", "file", "diff", "cmp", "jq",
     "sed", "md5sum", "sha1sum", "sha256sum", "shasum", "b2sum", "git"}
)  # fmt: skip
_GIT_READERS = frozenset({"status", "diff", "log", "show", "blame", "ls-files", "ls-tree", "cat-file", "check-ignore"})
_UNIX_DELETERS = frozenset({"rm", "rmdir", "mv"})
_WINDOWS_DELETERS = frozenset({"remove-item", "move-item", "del", "rd", "erase", "ri"})


def _segments(command: str) -> list[list[str]] | None:
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split, lexer.commenters = True, ""
        tokens = list(lexer)
    except ValueError:
        return None
    found: list[list[str]] = [[]]
    for token in tokens:
        if set(token) <= set(";|&"):
            found.append([])
        else:
            found[-1].append(token)
    return [s for s in found if s]


def _reads(name: str, args: list[str]) -> bool:
    if name not in _READERS:
        return False
    if name == "git":
        return bool(args) and args[0] in _GIT_READERS and not any(a.startswith("--ou") for a in args)
    if name == "sed":
        script = next((a for a in args if not a.startswith("-")), "")
        flags = [a for a in args if a.startswith("-")]
        return flags == ["-n"] and re.fullmatch(r"[\d,$]*p|/[^/]*/p", script) is not None
    return True


def _elsewhere(path: str, cwd: Path) -> bool:
    """Whether a real path is outside every settings folder and the plugin, and a parent of none."""
    parts = path.lower().split("/")
    named = any(MENTION.fullmatch(p) or p == FOLDER for p in parts)
    return not (named or in_plugin(path, cwd) or holds(path, cwd))


def _clear(word: str, cwd: Path) -> bool:
    """A path with a literal folder part that is a real folder elsewhere; a glob only in its last part."""
    text = os.path.expanduser(word)
    folder, _, last = text.rpartition("/")
    folder = folder or ("/" if text.startswith("/") else ".")
    if GLOB.search(folder):
        return False
    here = os.path.realpath(cwd)
    real = os.path.realpath(os.path.join(here, folder))
    if real != os.path.normpath(os.path.join(here, folder)) or not os.path.isdir(real) or not _elsewhere(real, cwd):
        return False
    if GLOB.search(last):
        hidden = last.startswith(".")
        names = [n for n in os.listdir(real) if (hidden or not n.startswith(".")) and fnmatch.fnmatch(n, last)]
    else:
        names = [last]
    for name in names:
        full = os.path.join(real, name)
        if MENTION.fullmatch(name):
            return False
        if (os.path.isdir(full) or os.path.islink(full)) and not _elsewhere(os.path.realpath(full), cwd):
            return False
    return True


def _deletes(name: str, args: list[str], cwd: Path, *, backslashed: bool) -> bool:
    if name not in _WINDOWS_DELETERS and (name not in _UNIX_DELETERS or backslashed):
        return False
    switches = [a for a in args if a.startswith("-") or (name in _WINDOWS_DELETERS and len(a) == 2 and a[0] == "/")]  # noqa: PLR2004
    if any("=" in s or ":" in s or s.startswith(("-t", "--t")) for s in switches):
        return False
    paths = [a for a in args if a not in switches]
    return bool(paths) and all(_clear(p, cwd) for p in paths)


def allows(command: str, cwd: Path, *, deletes: bool) -> bool:
    """Whether the floor's refusal is lifted: every command reads, or (`deletes`) deletes or moves elsewhere."""
    if _NOT_SIMPLE.search(command):
        return False
    backslashed = "\\" in command
    lines = _segments(command.replace("\\", "/"))
    if not lines:
        return False
    for words in lines:
        name, args = words[0].lower(), words[1:]
        if not (_reads(name, args) or (deletes and _deletes(name, args, cwd, backslashed=backslashed))):
            return False
    return True
