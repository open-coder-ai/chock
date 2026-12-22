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


def is_glob(text: str) -> bool:
    return bool(_GLOB.search(text))


def base_is(text: str, wanted: str) -> bool:
    """Whether the last segment of a folded path is `wanted`, or a glob or brace list that can name it."""
    for spelling in braces(text):
        base = spelling.rstrip("/").rsplit("/", 1)[-1]
        if base == wanted or (_GLOB.search(base) and fnmatch.fnmatchcase(wanted, base)):
            return True
    return False


@functools.lru_cache(maxsize=4096)
def resolved(path: str) -> str:
    """`path` with links followed; itself when it cannot be read."""
    try:
        return os.path.realpath(path)
    except (OSError, ValueError):
        return path


def real_path(token: str, cwd: Path) -> str:
    """The folded path `token` names once `~` is expanded and links are followed, from `cwd`."""
    return fold(resolved(os.path.join(cwd, os.path.expanduser(token))))


def names_file(token: str, cwd: Path, wanted: str, *, folder: str = "") -> bool:
    """Whether a word can name the file `wanted`: by that name, through a link, or by a glob that can reach it.

    A glob that spells none of the name (`*`, `*.json`) counts only where the file exists, or in `folder`.
    """
    extension = os.path.splitext(wanted)[1]
    for spelling in braces(token.replace("\\", "/")):
        if fold(spelling).rsplit("/", 1)[-1] == wanted:
            return True
        parent, base = os.path.split(os.path.join(cwd, os.path.expanduser(spelling)))
        if base_is(base.lower(), wanted):
            inside = bool(folder) and os.path.basename(os.path.normpath(parent)).lower() == folder
            spelled = _GLOB.sub("", base.lower()).removesuffix(extension).strip(".]")
            if spelled or inside or os.path.isfile(os.path.join(parent, wanted)):
                return True
    return real_path(token, cwd).rsplit("/", 1)[-1] == wanted


def can_name(part: str, wanted: str) -> bool:
    """Whether one path part is `wanted`, or a glob the shell would expand to it (a dot name needs its dot)."""
    if part == wanted:
        return True
    hidden = wanted.startswith(".") and not part.startswith(".")
    return bool(_GLOB.search(part)) and not hidden and fnmatch.fnmatchcase(wanted, part)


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
