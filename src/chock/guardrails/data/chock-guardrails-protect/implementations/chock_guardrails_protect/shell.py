"""A command line read as words, segments and command names (stdlib only)."""

from __future__ import annotations

import re
import shlex

#: Commands that only read the files they name (a write redirection is judged on its own).
READERS = frozenset(
    {
        "cat", "less", "more", "head", "tail", "grep", "egrep", "fgrep", "rg", "ag", "wc", "ls", "dir", "stat",
        "file", "diff", "cmp", "jq", "md5sum", "sha1sum", "sha256sum", "shasum", "b2sum", "echo", "printf",
        "test", "realpath", "readlink", "basename", "dirname", "od", "xxd", "hexdump", "strings", "bat",
        "get-content", "gc", "type", "select-string", "get-item", "get-childitem", "test-path",
    }
)  # fmt: skip
_SEPARATORS = frozenset({";", "&", "&&", "|", "||", "|&", "(", ")", ";;"})
_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")
_EXE = ".exe"


def _tokens(command: str) -> list[str]:
    """Shell words and operators; a newline separates commands. Unbalanced quotes fall back to a plain split."""
    text = command.replace("\r", "\n").replace("\n", " ; ")
    try:
        lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        return list(lexer)
    except ValueError:
        return text.split()


def _segments(tokens: list[str]) -> list[list[str]]:
    segments, current = [], []
    for token in tokens:
        if token in _SEPARATORS:
            segments.append(current)
            current = []
        else:
            current.append(token)
    return [s for s in [*segments, current] if s]


def _command(words: list[str]) -> tuple[str, list[str]]:
    """The segment's command name (lower-cased, `.exe` dropped) and its arguments, past leading assignments."""
    rest = list(words)
    while rest and _ASSIGNMENT.match(rest[0]):
        rest.pop(0)
    if not rest:
        return "", []
    name = rest[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name.removesuffix(_EXE), rest[1:]


def _basenames(words: list[str]) -> list[str]:
    return [w.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(_EXE) for w in words]
