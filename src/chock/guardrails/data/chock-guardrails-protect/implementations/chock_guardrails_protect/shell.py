"""A command line read as words, segments and command names (stdlib only)."""

from __future__ import annotations

import codecs
import functools
import re
import shlex

_SEPARATORS = frozenset({";", "&", "&&", "|", "||", "|&", "(", ")", ";;"})
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")
EXE = ".exe"
#: Words that run, or introduce, the command after them.
_WRAPPERS = frozenset(
    {"sudo", "doas", "nohup", "nice", "env", "command", "builtin", "exec", "timeout", "time", "stdbuf", "do",
     "then", "else", "elif", "if", "while", "until", "{", "!"}
)  # fmt: skip
#: Flags of a wrapper or of xargs whose value is the next word.
_VALUED = frozenset({"-u", "-n", "-i", "-p", "-d", "-l", "-g", "-s", "-c", "--chdir"})
#: Commands whose quoted argument is itself a command line.
_SHELLS = frozenset(
    {"sh", "bash", "zsh", "dash", "ksh", "fish", "eval", "pwsh", "powershell", "cmd", "su", "script", "runuser",
     "watch"}
)  # fmt: skip
_CONTINUED = re.compile(r"\\\r?\n")
_ANSI_C = re.compile(r"\$'((?:[^'\\]|\\.)*)'")
#: `${name:?}`, `${name:-word}` and friends stand for the variable.
_GUARDED = re.compile(r"\$\{(\w+):?[?\-=+][^{}]*\}")
_HEREDOC = re.compile(r"""<<-?\s*(?:'(\w+)'|"(\w+)")""")
#: A here-document with a quoted delimiter is plain text to these: it names files without using them.
_TEXT_TAKERS = re.compile(r"""^\s*(?:(?:git|gh)\b[^|]*?)?(?:\$\(\s*)?(?:cat|git|gh)\b""")


@functools.lru_cache(maxsize=16)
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


def quoted_lines(words: tuple[str, ...]) -> list[str]:
    """The command lines a segment quotes for a shell, `watch`, a git alias or `git submodule foreach`."""
    name, args, _ = unwrapped(words)
    if name in _SHELLS:
        return [a for a in args if " " in a]
    if name != "git":
        return []
    found = [a.partition("=!")[2] for a in args if a.startswith("alias.") and "=!" in a]
    if "submodule" in args and "foreach" in args:
        found += [a for a in args[args.index("foreach") + 1 :] if " " in a]
    return found


def is_redirect(token: str) -> bool:
    return ">" in token and set(token) <= set("<>&|0123456789")


def split_redirects(words: list[str] | tuple[str, ...]) -> tuple[list[str], list[str]]:
    """(the words a command reads as arguments, the files its redirections write)."""
    plain: list[str] = []
    targets: list[str] = []
    skip = False
    for i, token in enumerate(words):
        if skip:
            skip = False
        elif is_redirect(token):
            targets += words[i + 1 : i + 2]
            skip = True
        else:
            plain.append(token)
    return plain, targets


def without_heredocs(command: str) -> str:
    """`command` without the bodies of quoted here-documents fed to `cat`, `git` or `gh` and piped nowhere."""
    kept, end = [], None
    for line in command.split("\n"):
        if end is not None:
            end = None if line.strip() == end else end
            continue
        match = _HEREDOC.search(line)
        if match and "|" not in line and _TEXT_TAKERS.match(line):
            end = match.group(1) or match.group(2)
            line = line[: match.start()] + line[match.end() :]  # noqa: PLW2901 -- the line without its marker
        kept.append(line)
    return "\n".join(kept)


def _decoded(match: re.Match) -> str:
    try:
        return shlex.quote(codecs.decode(match.group(1), "unicode_escape"))
    except (UnicodeDecodeError, ValueError):
        return match.group(0)


def joined(command: str) -> str:
    """The line as the shell joins it: continuations, `$'...'` escapes and `${name:?}` resolved."""
    return _GUARDED.sub(r"${\1}", _ANSI_C.sub(_decoded, _CONTINUED.sub("", command)))
