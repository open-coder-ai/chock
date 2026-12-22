"""The narrow, certain exceptions to the floor: what only reads, and what only looks like a protected name.

Each one proves its case from the text and what exists on disk; anything it cannot prove stays refused. Stdlib only.
"""

from __future__ import annotations

import itertools
import os
import re

from .names import braces, fold, is_glob, resolved
from .shell import ASSIGNMENT, command_of, is_redirect, segments, unwrapped
from .where import FOLDER, Place

#: Commands that only read the files they name (a write redirection is judged on its own).
READERS = frozenset(
    {
        "cat", "less", "more", "head", "tail", "grep", "egrep", "fgrep", "rg", "ag", "wc", "ls", "dir", "stat",
        "file", "diff", "cmp", "jq", "md5sum", "sha1sum", "sha256sum", "shasum", "b2sum", "echo", "printf",
        "test", "realpath", "readlink", "basename", "dirname", "od", "xxd", "hexdump", "strings", "bat",
        "get-content", "gc", "type", "select-string", "get-item", "get-childitem", "test-path",
    }
)  # fmt: skip
#: git subcommands that leave the working tree's files as they are.
GIT_READERS = frozenset({"status", "diff", "log", "show", "blame", "grep", "ls-files", "add", "commit", "rev-parse"})
#: Words that change no file: a loop's header and end, a folder change.
_NEUTRAL = frozenset({"", "for", "done", "fi", "esac", "}", "cd", "pushd", "popd", "true", "false", "[", "[["})
_PROSE_FLAGS = re.compile(r"-[a-z]*m|--message|--title|--body|--notes")
_PROSE_JOINED = re.compile(r"(--message|--title|--body|--notes)=([^$`]*)", re.DOTALL)
_SED_PRINT = re.compile(r"(?:[\d$]+(?:,[\d$]+)?)?p|/[^/]*/p")
_SED_FLAGS = frozenset({"-n", "-E", "-r"})
_FIND_ACTIONS = ("-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls")
#: The one shape of interpreter code proven to read: load JSON from a file or standard input and print it.
_JSON_LOAD = re.compile(
    r"""\s*import\s+(?:json|sys)(?:\s*,\s*(?:json|sys))*\s*;\s*(?:print\()?\s*"""
    r"""json\.load\((?:open\(['"][^'"]*['"]\)|sys\.stdin)\)(?:\[[^\]\[()]*\])*\s*\)?\s*"""
)
_SUBSTITUTION = re.compile(r"\$\(([^()]*)\)")
#: Commands whose globs the shell expands, so what a glob can reach is what exists where it is used.
_SHELL_GLOB = frozenset(
    {"rm", "mv", "cp", "rmdir", "sed", "chmod", "touch", "del", "erase", "rd", "remove-item", "ri", "copy-item",
     "move-item"}
)  # fmt: skip
_PLAIN_PATH = re.compile(r"[\w./~\\*?\[\]{},+-]+")
_SAMPLES = ("guardrails.json", "guardrails.sha256")


def _sed_prints(args: list[str]) -> bool:
    flags = [a for a in args if a.startswith("-")]
    scripts = [a for a in args if not a.startswith("-")][:1]
    return "-n" in flags and set(flags) <= _SED_FLAGS and all(_SED_PRINT.fullmatch(s) for s in scripts)


def _find_reads(args: list[str]) -> bool:
    if not any(a in _FIND_ACTIONS for a in args):
        return True
    empty_folders = "-empty" in args and "d" in args[args.index("-type") + 1 :][:1] if "-type" in args else False
    return empty_folders and not any(a in _FIND_ACTIONS[1:] for a in args)


def _python_reads(args: list[str]) -> bool:
    if args[:2] == ["-m", "json.tool"]:
        return len([a for a in args[2:] if not a.startswith("-") and a != "<"]) <= 1
    return len(args) == len(["-c", "code"]) and args[0] == "-c" and bool(_JSON_LOAD.fullmatch(args[1]))


def is_read(words: tuple[str, ...]) -> bool:
    """Whether a segment is certain to change no file by its words (redirections are judged apart)."""
    name, args = command_of(words)
    if name in ("do", "then", "else", "if", "while") and args:
        return is_read(tuple(args))
    if name in READERS or name in _NEUTRAL:
        return not (name == "xxd" and "-r" in args)
    if name == "xargs":
        return unwrapped(words)[0] in READERS
    shape = _SHAPES.get(name)
    return bool(shape and shape(args))


def _shell_reads(args: list[str]) -> bool:
    return len(args) == len(["-c", "line"]) and args[0] == "-c" and only_reads(args[1])


def _gh_reads(args: list[str]) -> bool:
    return args[:1] in (["pr"], ["issue"]) and args[1:2] in (["create"], ["edit"], ["comment"], ["view"])


def _git_reads(args: list[str]) -> bool:
    sub = next((a for a in args if not a.startswith("-")), "")
    return sub in GIT_READERS and not any(a.startswith("--output") for a in args)


_SHAPES = {
    "sed": _sed_prints,
    "find": _find_reads,
    "python": _python_reads,
    "python3": _python_reads,
    **dict.fromkeys(("bash", "sh", "zsh", "dash", "pwsh", "powershell"), _shell_reads),
    "gh": _gh_reads,
    "git": _git_reads,
}


def only_reads(command: str) -> bool:
    """Whether every part of a line only reads: no redirection to a file, no substitution that does more."""
    if "`" in command:
        return False
    inner = _SUBSTITUTION.findall(command)
    if not all(only_reads(part) for part in inner):
        return False
    rest = _SUBSTITUTION.sub("x", command)
    if "$(" in rest:
        return False
    lines = segments(rest)
    return all(not any(is_redirect(w) for w in words) and is_read(words) for words in lines)


def without_prose(words: tuple[str, ...]) -> tuple[str, ...]:
    """A git or gh segment with the text of its commit message, title or body blanked: text is not a path."""
    if command_of(words)[0] not in ("git", "gh"):
        return words
    kept = [_PROSE_JOINED.sub(r"\1=", w) if _PROSE_JOINED.fullmatch(w) else w for w in words]
    for i, word in enumerate(words[:-1]):
        if _PROSE_FLAGS.fullmatch(word) and "$" not in words[i + 1] and "`" not in words[i + 1]:
            kept[i + 1] = ""
    return tuple(kept)


def copies_out(words: tuple[str, ...], place: Place) -> bool:
    """Whether a segment only copies or archives from the settings folder to somewhere that holds no settings."""
    name, args = command_of(words)
    flags = [a for a in args if a.startswith("-")]
    paths = [a for a in args if not a.startswith("-")]
    if name in ("cp", "rsync") and len(paths) > 1 and all(re.fullmatch(r"-[arRpv]+", f) for f in flags):
        destination = paths[-1]
    elif name == "copy-item" and {f.lower() for f in flags} <= {"-destination", "-path", "-literalpath", "-recurse"}:
        named = [b for a, b in itertools.pairwise(args) if a.lower() == "-destination"]
        destination = (named or paths[1:] or ["$"])[0]
    elif name == "tar" and args and re.fullmatch(r"-?c[vzjJ]*f", args[0]) and len(args) > 2:  # noqa: PLR2004
        destination = args[1]
        if any(f.startswith("--") for f in flags):
            return False
    else:
        return False
    if place.here is None or "$" in destination or "`" in destination:
        return False
    found = place.paths(destination)
    return not place.holds(destination) and not any(FOLDER in fold(p).split("/") or p == place.home for p in found)


def glob_misses_folder(word: str, command: str, place: Place) -> bool:
    """Whether a glob is certain not to stand for `.chock`: the shell never expands a dot name without its dot."""
    if place.here is None or command not in _SHELL_GLOB or not _PLAIN_PATH.fullmatch(word):
        return False
    for spelling in braces(word.replace("\\", "/")):
        base = spelling.rstrip("/").rsplit("/", 1)[-1]
        if not is_glob(base) or base.startswith(".") or FOLDER in fold(spelling):
            return False
        if any(FOLDER in fold(p).split("/") for p in place.paths(spelling)):
            return False
    return True


def same_name_elsewhere(word: str, command: str, place: Place, samples: tuple[str, ...] = _SAMPLES) -> bool:
    """Whether a word that looks protected is certain not to be: outside `.chock`, or a glob that reaches nothing."""
    if place.here is None or ASSIGNMENT.match(word) or word.startswith("-") or not _PLAIN_PATH.fullmatch(word):
        return False
    for spelling in braces(word.replace("\\", "/")):
        paths = place.paths(spelling)
        if any(FOLDER in fold(p).split("/") for p in paths) or FOLDER in fold(spelling):
            return False
        head, base = os.path.split(paths[0])
        if not is_glob(spelling):
            continue
        if command not in _SHELL_GLOB or is_glob(head):
            return False
        if is_glob(base) and any(os.path.isfile(os.path.join(resolved(head), s)) for s in samples):
            return False
    return True
