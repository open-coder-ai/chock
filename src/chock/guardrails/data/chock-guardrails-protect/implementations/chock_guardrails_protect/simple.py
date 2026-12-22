"""The one exception to the floor, for a simple line only: pure readers, and deletes of what lies elsewhere."""

from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path

from .words import FOLDER, GLOB, MENTION, holds, in_plugin, tokens

#: A line with any of these is not simple: expansion, redirection, grouping, comments, a second line, `=word`, and
#: any backslash, which can quote a quote and so hide the commands after it.
NOT_SIMPLE = re.compile(r"[$`<>(){}\n\r#\\]|(?:^|\s)=")
_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
_READERS = frozenset(
    {"cat", "head", "tail", "less", "wc", "grep", "egrep", "fgrep", "ls", "stat", "file", "diff", "cmp", "jq",
     "sed", "md5sum", "sha1sum", "sha256sum", "shasum", "b2sum", "git"}
)  # fmt: skip
_GIT_READERS = frozenset({"status", "diff", "log", "show", "blame", "ls-files", "ls-tree", "cat-file", "check-ignore"})
_DELETERS = frozenset({"rm", "rmdir", "mv"})
#: The only options a lifted delete or move may carry: none takes a target.
_OPTION = re.compile(r"-[rRfvind]+|--(?:recursive|force|verbose)?")
#: Files the floor protects wherever they are: an install marker and the log's settings.
_ANYWHERE = frozenset({"chock.selection.json", "chock-log.json"})
#: What makes one word several names, or a glob more than `*` and `?`.
_LISTED = re.compile(r"[,\[\]!^]")


def filters(name: str, args: list[str]) -> bool:
    """Whether a program only passes its input on: no option that writes a file or runs a program."""
    if name == "sort":
        return not any(a.startswith(("--o", "--co")) or re.match(r"-[^-]*o", a) for a in args)
    if name == "uniq":  # its second operand is a file it writes
        return all(a.startswith("-") for a in args)
    return name in ("tr", "cut", "nl", "column")


def _segments(command: str) -> list[tuple[list[str], bool]]:
    """(words, fed by a pipe) of each command; none where a quoted word holds a separator or quotes do not match."""
    if any(set(";&|") & set(quoted) for quoted in _QUOTED.findall(command)):
        return []
    try:
        found: list[tuple[list[str], bool]] = [([], False)]
        for token in tokens(command):
            if set(token) <= set(";|&"):
                found.append(([], token in ("|", "|&")))
            else:
                found[-1][0].append(token)
    except ValueError:
        return []
    return [s for s in found if s[0]]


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
    named = any(MENTION.fullmatch(p) or p == FOLDER for p in parts) or parts[-1] in _ANYWHERE
    return not (named or in_plugin(path) or holds(path, cwd))


def _clear(word: str, cwd: Path) -> bool:
    """A path with a literal folder part that is a real folder elsewhere; a glob only in its last part."""
    text = os.path.expanduser(word)
    folder, _, last = text.rpartition("/")
    folder = folder or ("/" if text.startswith("/") else ".")
    if GLOB.search(folder) or _LISTED.search(word):
        return False
    here = os.path.realpath(cwd)
    real = os.path.realpath(os.path.join(here, folder))
    if real != os.path.normpath(os.path.join(here, folder)) or not os.path.isdir(real) or not _elsewhere(real, cwd):
        return False
    if GLOB.search(last):  # what it matches on disk now
        hidden = last.startswith(".")
        names = [n for n in os.listdir(real) if (hidden or not n.startswith(".")) and fnmatch.fnmatch(n, last)]
    else:
        names = [last]
    for name in names:
        full = os.path.join(real, name)
        if MENTION.fullmatch(name) or name.lower() in _ANYWHERE:
            return False
        if (os.path.isdir(full) or os.path.islink(full)) and not _elsewhere(os.path.realpath(full), cwd):
            return False
    return True


def _deletes(name: str, args: list[str], cwd: Path) -> bool:
    if name not in _DELETERS:
        return False
    options = [a for a in args if a.startswith("-")]
    paths = [a for a in args if a not in options]
    return all(map(_OPTION.fullmatch, options)) and bool(paths) and all(_clear(p, cwd) for p in paths)


def allows(command: str, cwd: Path, *, deletes: bool) -> bool:
    """Whether the floor's refusal is lifted: every command reads, or (`deletes`) deletes or moves elsewhere."""
    if NOT_SIMPLE.search(command):
        return False
    lines = _segments(command)
    for words, piped in lines:
        name, args = words[0].lower(), words[1:]
        reads = _reads(name, args) or (piped and filters(name, args))
        if not (reads or (deletes and _deletes(name, args, cwd))):
            return False
    return bool(lines)
