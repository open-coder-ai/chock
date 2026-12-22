"""The added refusals' own reading of a line: words, segments and the paths they name (stdlib only)."""

from __future__ import annotations

import fnmatch
import functools
import itertools
import os
import re
import shlex
from pathlib import Path

from .names import braces, fold, glob_is, real_path

FOLDER = ".chock"
#: `.chock` as a path part anywhere in a word, or the short name Windows gives it.
MENTION = re.compile(r"\.chock(?![\w-])|chock~\d", re.IGNORECASE)
GLOB = re.compile(r"[*?\[]")
UNRESOLVED = re.compile(r"[$`]")
ASSIGNMENT = re.compile(r"^\$?([A-Za-z_]\w*)\+?=(.*)$", re.DOTALL)
_REFERENCE = re.compile(r"\$\{?([A-Za-z_]\w*)\}?")
_ANSI = re.compile(r"\$'([^'\n]*)'")
_HOME = re.compile(r"^(?:~|\$HOME\b|\$\{HOME\}|\$env:USERPROFILE\b)", re.IGNORECASE)
_PWD = re.compile(r"^(?:\$PWD\b|\$\{PWD\})")
_FALLBACK = re.compile(r"[;&|()<>]+|[^\s;&|()<>'\"]+")
_PLUGIN_VARIABLE = re.compile(r"\$(?:env:)?\{?\w*PLUGIN_ROOT", re.IGNORECASE)
_KEYWORDS = frozenset({"do", "then", "else", "elif", "if", "while", "until", "!", "{", "}", "time"})


def _installed(file: str) -> str:
    """The folder of the plugin this guard runs from (`<plugin>/scripts/chock-guardrails-protect/...`), else ""."""
    for folder in Path(os.path.realpath(file)).parents:
        if folder.name == "chock-guardrails-protect" and folder.parent.name == "scripts":
            return folder.parent.parent.as_posix()
    return ""


PLUGIN = _installed(__file__)


@functools.lru_cache(maxsize=8)
def lex(text: str) -> list[str]:
    """Shell words and operators with `#` kept as text; a newline separates commands."""
    joined = text.replace("\r", "\n").replace("\n", " ; ")
    try:
        lexer = shlex.shlex(joined, posix=True, punctuation_chars=True)
        lexer.whitespace_split, lexer.commenters = True, ""
        return list(lexer)
    except ValueError:
        return _FALLBACK.findall(joined)


def views(command: str) -> list[str]:
    """The line as written and, where it has backslashes, with them read as Windows separators."""
    text = _ANSI.sub(lambda m: m[1].encode("latin-1", "replace").decode("unicode_escape", "ignore"), command)
    text = text.replace("\\\r\n", "").replace("\\\n", "").replace("`", " ` ")
    return [text, text.replace("\\", "/")] if "\\" in text else [text]


def segments(tokens: list[str]) -> list[tuple[list[str], list[str]]]:
    """(words, redirection targets) of each command."""
    found: list[tuple[list[str], list[str]]] = [([], [])]
    redirected = False
    for token in tokens:
        if token and set(token) <= set("();|&"):
            found.append(([], []))
            redirected = False
        elif set(token) <= set("<>&|") and ">" in token:
            redirected = True
        else:
            found[-1][1 if redirected else 0].append(token)
            redirected = False
    return [s for s in found if s[0] or s[1]]


def program(words: list[str]) -> tuple[str, list[str]]:
    """The command's name (lower-cased, `.exe` dropped) and arguments, past assignments and shell keywords."""
    rest = list(itertools.dropwhile(_leads, words))
    return (basename(rest[0]), rest[1:]) if rest else ("", [])


@functools.lru_cache(maxsize=65536)
def _leads(word: str) -> bool:
    """Whether a word comes before a command's name."""
    return word in _KEYWORDS or ASSIGNMENT.match(word) is not None


@functools.lru_cache(maxsize=65536)
def basename(word: str) -> str:
    return word.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")


def expanded(words: list[str], limit: int) -> list[str]:
    """Words with `$name` set earlier on the line put in, never to more text in all than the line holds."""
    if "$" not in "".join(words):
        return words
    values: dict[str, str] = {}
    found = []
    for word in words:
        if "$" in word and values:
            longest = len(word) + sum(len(values.get(n, "")) for n in _REFERENCE.findall(word))
            if longest <= limit:
                word = _REFERENCE.sub(lambda m: values.get(m[1], m[0]), word)  # noqa: PLW2901 -- what it expands to
                limit -= len(word)
        match = ASSIGNMENT.match(word)
        if match:
            values[match[1]] = match[2]
        found.append(word)
    return found


def place(word: str, cwd: Path) -> str:
    """A word with the home and working folder put in, from `cwd`."""
    home = os.path.expanduser("~")
    text = _PWD.sub(lambda _: str(cwd), _HOME.sub(lambda _: home, word.replace("\\", "/")))
    return os.path.normpath(os.path.join(cwd, text))


@functools.lru_cache(maxsize=8)
def anchors(cwd: Path) -> list[str]:
    """Every settings folder a command run here could reach by a parent: here, above, home; and the plugin."""
    folders = [str(cwd), *map(str, Path(cwd).parents), os.path.expanduser("~")]
    found = [os.path.join(f, FOLDER) for f in folders]
    return [a for a in [*found, PLUGIN] if a and os.path.isdir(a)]


@functools.lru_cache(maxsize=65536)
def holds(path: str, cwd: Path) -> bool:
    """Whether a folder holds a settings folder or the plugin. The filesystem root is left to other policies."""
    if not os.path.lexists(path):  # nothing is under a folder that is not there
        return False
    real = os.path.realpath(path)
    if os.path.dirname(real) == real:
        return False
    below = real.rstrip("/") + "/"
    return os.path.isdir(os.path.join(real, FOLDER)) or any(a.startswith(below) for a in anchors(cwd))


def in_plugin(path: str, cwd: Path) -> bool:
    """Whether a path (globs allowed) lies in the plugin; only its scripts when the work itself is inside it."""
    if not PLUGIN:
        return False
    home = Path(os.path.expanduser("~")).as_posix()
    inside = f"{Path(cwd).as_posix()}/".startswith(f"{PLUGIN}/") or home == PLUGIN
    wanted = fold(f"{PLUGIN}/scripts" if inside else PLUGIN).split("/")
    parts = fold(path).split("/")
    return len(parts) >= len(wanted) and all(
        w == p or (GLOB.search(p) is not None and fnmatch.fnmatchcase(w, p))
        for w, p in zip(wanted, parts, strict=False)
    )


@functools.lru_cache(maxsize=65536)
def mentions(word: str, cwd: Path) -> bool:
    """Whether a word names a settings folder or the plugin: as text, through a glob, a brace list or a link."""
    if any(MENTION.search(s) for s in braces(word)):
        return True
    if PLUGIN and (_PLUGIN_VARIABLE.search(word) or fold(PLUGIN) + "/" in fold(word) + "/"):
        return True
    text = word.replace("\\", "/")
    parts = text.lower().split("/")
    spelled = [p for i, p in enumerate(parts) if p.startswith(".c") or (p.startswith(".") and i + 1 < len(parts))]
    if any(glob_is(p, FOLDER) for p in spelled):
        return True
    if not text or any(c.isspace() for c in text):
        return False
    real = real_path(text, cwd)
    return f"/{FOLDER}/" in f"{real}/" or in_plugin(real, cwd)
