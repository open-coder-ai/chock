"""A command line read as words, segments and command names (stdlib only)."""

from __future__ import annotations

import codecs
import functools
import re
import shlex

from .names import assembled

#: Commands that only read the files they name (a write redirection is judged on its own).
READERS = frozenset(
    {
        "cat", "less", "more", "head", "tail", "grep", "egrep", "fgrep", "rg", "ag", "wc", "ls", "dir", "stat",
        "file", "diff", "cmp", "jq", "md5sum", "sha1sum", "sha256sum", "shasum", "b2sum", "echo", "printf",
        "test", "realpath", "readlink", "basename", "dirname", "od", "xxd", "hexdump", "strings", "bat", "du",
        "get-content", "gc", "type", "select-string", "get-item", "get-childitem", "gci", "test-path",
    }
)  # fmt: skip
#: Words that run the command after them.
_WRAPPERS = frozenset(
    {"sudo", "doas", "nohup", "nice", "env", "command", "builtin", "exec", "timeout", "time", "stdbuf", "do",
     "then", "else", "{", "!"}
)  # fmt: skip
#: Flags of a wrapper or of xargs whose value is the next word.
_VALUED = frozenset({"-u", "-n", "-i", "-p", "-d", "-l", "-g", "-s"})
_SEPARATORS = frozenset({";", "&", "&&", "|", "||", "|&", "(", ")", ";;"})
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")
EXE = ".exe"
_CONTINUED = re.compile(r"\\\r?\n")
_ANSI_C = re.compile(r"\$'((?:[^'\\]|\\.)*)'")
#: `${name:?}`, `${name:-word}` and friends stand for the variable.
_GUARDED = re.compile(r"\$\{(\w+):?[?\-=+][^{}]*\}")
#: A commit message or a title is text about files, not a use of them.
_PROSE = re.compile(
    r"""(\b(?:git|gh)\b[^;&|\n]*?\s(?:-[a-zA-Z]*m|--message|--title|--body|--grep|-t|-b)(?:=|\s+))"""
    r"""("(?:[^"$`\\]|\\.)+"|'[^']+')"""
)


def _decoded(match: re.Match) -> str:
    try:
        return shlex.quote(codecs.decode(match.group(1), "unicode_escape"))
    except (UnicodeDecodeError, ValueError):
        return match.group(0)


def readings(command: str) -> list[str]:
    """The ways the line can be read: as the shell joins it, with `\\` as a path separator, with variables filled."""
    text = _GUARDED.sub(r"${\1}", _ANSI_C.sub(_decoded, _CONTINUED.sub("", command)))
    previous = ""
    while previous != text:
        previous, text = text, _PROSE.sub(r"\1-", text)
    slashed = text.replace("\\", "/")
    return list(dict.fromkeys((text, slashed, assembled(text), assembled(slashed))))


@functools.lru_cache(maxsize=64)
def segments(command: str) -> tuple[tuple[str, ...], ...]:
    """The line's simple commands: shell words split at operators and newlines; unbalanced quotes split plainly."""
    text = command.replace("\r", "\n").replace("\n", " ; ")
    try:
        lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        tokens = text.split()
    found, current = [], []
    for token in tokens:
        if token in _SEPARATORS:
            found.append(tuple(current))
            current = []
        else:
            current.append(token)
    return tuple(s for s in [*found, tuple(current)] if s)


def basename(word: str) -> str:
    """A word's last path part, lower-cased, `.exe` dropped."""
    return word.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(EXE)


def command_of(words: list[str] | tuple[str, ...]) -> tuple[str, list[str]]:
    """The segment's command name and its arguments, past leading assignments."""
    rest = list(words)
    while rest and ASSIGNMENT.match(rest[0]):
        rest.pop(0)
    return (basename(rest[0]), rest[1:]) if rest else ("", [])


def unwrapped(words: tuple[str, ...]) -> tuple[str, list[str], bool]:
    """(the command really run, its arguments, whether `xargs` feeds it), past wrappers such as `sudo` or `do`."""
    name, args = command_of(words)
    fed = False
    while name in _WRAPPERS or name == "xargs":
        fed = fed or name == "xargs"
        rest = list(args)
        while rest and (rest[0].startswith("-") or ASSIGNMENT.match(rest[0])):
            flag = rest.pop(0)
            if flag.lower() in _VALUED and rest:
                rest.pop(0)
        if name == "timeout" and rest:
            rest.pop(0)
        name, args = command_of(rest)
    return name, args, fed


def _is_redirect(token: str) -> bool:
    return ">" in token and set(token) <= set("<>&|0123456789")


def split_redirects(words: list[str] | tuple[str, ...]) -> tuple[list[str], list[str]]:
    """(the words a command reads as arguments, the files its redirections write)."""
    plain: list[str] = []
    targets: list[str] = []
    skip = False
    for i, token in enumerate(words):
        if skip:
            skip = False
        elif _is_redirect(token):
            targets += words[i + 1 : i + 2]
            skip = True
        else:
            plain.append(token)
    return plain, targets
