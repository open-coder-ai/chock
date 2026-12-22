"""Path folding for the self-protection guard: case, slashes, dots, braces, globs and links (stdlib only)."""

from __future__ import annotations

import fnmatch
import os
import posixpath
import re
from pathlib import Path

_GLOB = re.compile(r"[*?\[]")
_BRACES = re.compile(r"\{([^{}]*)\}")
#: A trailing path part that stands for everything in the folder before it.
_EVERYTHING = frozenset({"*", "**", ".*"})
_SET = re.compile(r"(?:^|[\s;&|(])([A-Za-z_]\w*)=([^\s;&|()<>`]*)")
#: Bounds on filling variables in, so that a long or self-doubling line stays quick to judge.
_MAX_VARIABLES, _MAX_VALUE = 32, 256
#: Two quoted literals joined by `+` or `,`.
_GLUE = re.compile(r"""['"]\s*[+,]\s*['"]""")


def fold(path: str) -> str:
    """`path` lower-cased, backslashes read as slashes, `//`, `/./` and `..` folded."""
    text = path.replace("\\", "/").lower()
    if not text:
        return text
    return posixpath.normpath(re.sub(r"/{2,}", "/", text))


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


def base_is(text: str, wanted: str) -> bool:
    """Whether the last segment of a folded path is `wanted`, or a glob or brace list that can name it."""
    for spelling in braces(text):
        base = spelling.rstrip("/").rsplit("/", 1)[-1]
        if base == wanted or (_GLOB.search(base) and fnmatch.fnmatchcase(wanted, base)):
            return True
    return False


def real_path(token: str, cwd: Path) -> str:
    """The folded path `token` names once `~` is expanded and links are followed, from `cwd`."""
    try:
        return fold(os.path.realpath(os.path.join(cwd, os.path.expanduser(token))))
    except (OSError, ValueError):
        return ""


def _can_name(part: str, wanted: str) -> bool:
    """Whether one path part is `wanted`, or a glob the shell would expand to it (a dot name needs its dot)."""
    if part == wanted:
        return True
    hidden = wanted.startswith(".") and not part.startswith(".")
    return bool(_GLOB.search(part)) and not hidden and fnmatch.fnmatchcase(wanted, part)


def holds_state(text: str) -> bool:
    """Whether a folded path is a `.chock` folder or its `state` folder, or everything inside one."""
    for spelling in braces(text):
        parts = [p for p in spelling.split("/") if p]
        while parts and parts[-1] in _EVERYTHING:
            parts.pop()
        if parts and _can_name(parts[-1], ".chock"):
            return True
        if len(parts) > 1 and _can_name(parts[-2], ".chock") and _can_name(parts[-1], "state"):
            return True
    return False


def assembled(command: str) -> str:
    """`command` with the variables it sets filled in and its joined literals put together."""
    values: dict[str, str] = {}

    def fill(text: str) -> str:
        for name, value in values.items():
            text = re.sub(rf"\$(?:\{{{name}\}}|{name}(?!\w))", lambda _, v=value: v, text)
        return text

    for name, value in _SET.findall(command)[:_MAX_VARIABLES]:
        values[name] = fill(value.strip("'\""))[:_MAX_VALUE]
    return _GLUE.sub("", fill(command))
