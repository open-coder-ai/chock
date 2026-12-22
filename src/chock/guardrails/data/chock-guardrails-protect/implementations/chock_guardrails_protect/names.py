"""Path folding for the self-protection guard: case, slashes, dots, braces, globs and links (stdlib only)."""

from __future__ import annotations

import fnmatch
import functools
import os
import posixpath
import re
from pathlib import Path

_GLOB = re.compile(r"[*?\[]")
_BRACES = re.compile(r"\{([^{}]*)\}")
_LONGEST_PATH = 4096


@functools.lru_cache(maxsize=65536)
def fold(path: str) -> str:
    """`path` lower-cased, backslashes read as slashes, `//`, `/./` and `..` folded."""
    text = path.replace("\\", "/").lower()
    if not text:
        return text
    return posixpath.normpath(re.sub(r"/{2,}", "/", text))


@functools.lru_cache(maxsize=4096)
def braces(text: str) -> list[str]:
    """Every spelling a brace list stands for (`{a,b}`), at most a few dozen."""
    found, todo = [], [text]
    while todo and len(found) < 64:  # noqa: PLR2004 -- a bound on expansion, not a rule
        item = todo.pop()
        match = _BRACES.search(item)
        if match is None:
            found.append(item)
            continue
        todo += [item[: match.start()] + part + item[match.end() :] for part in match.group(1).split(",")]
    return found


_BRACKET = re.compile(r"\[!?\]?[^\]]*\]")
_CLASS = re.compile(r"\[\[:[a-z]+:\]\]")


def glob_is(pattern: str, wanted: str) -> bool:
    """Whether a glob can name `wanted`; one that needs more characters than it has is not compiled."""
    if "[" in pattern:  # a shell's `[^x]` and `[[:alpha:]]`, which fnmatch reads otherwise
        pattern = _CLASS.sub("?", pattern).replace("[^", "[!")
    if not _GLOB.search(pattern) or len(_BRACKET.sub("?", pattern).replace("*", "")) > len(wanted):
        return False
    return fnmatch.fnmatchcase(wanted, pattern)


@functools.lru_cache(maxsize=65536)
def base_is(text: str, wanted: str) -> bool:
    """Whether the last segment of a folded path is `wanted`, or a glob or brace list that can name it."""
    for spelling in braces(text) if "{" in text else (text,):
        base = spelling.rstrip("/").rsplit("/", 1)[-1]
        if base == wanted or glob_is(base, wanted):
            return True
    return False


@functools.lru_cache(maxsize=64)
def _real_folder(folder: str) -> str:
    return os.path.realpath(folder)


@functools.lru_cache(maxsize=65536)
def real_path(token: str, cwd: Path) -> str:
    """The folded path `token` names once `~` is expanded and links are followed, from `cwd`."""
    if len(token) > _LONGEST_PATH:  # no system opens it
        return fold(token)
    try:
        if token not in (".", "..") and "/" not in token and not token.startswith("~"):
            folder = _real_folder(str(cwd))  # a bare name that is no link adds nothing to follow
            if not os.path.islink(os.path.join(folder, token)):
                return fold(os.path.join(folder, token))
        return fold(os.path.realpath(os.path.join(cwd, os.path.expanduser(token))))
    except (OSError, ValueError):
        return ""
