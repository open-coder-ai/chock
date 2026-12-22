"""Which words of a command are files it writes (stdlib only)."""

from __future__ import annotations

import re

from .shell import ASSIGNMENT, READERS, command_of

#: Copy or move and write only the destination (a move's sources are judged as deletes).
_COPIERS = frozenset({"cp", "rsync", "install", "copy-item", "copy", "scp", "mv", "move-item", "move"})
#: Can put a folder or a file in place of `.chock` or its `state`, or files inside them, through any argument.
_PLACERS = frozenset(
    {"ln", "unzip", "ditto", "touch", "mkfifo", "mknod", "truncate", "tee", "new-item", "ni", "set-content",
     "add-content", "out-file"}
)  # fmt: skip
#: Programs for which `-o` names an output file.
_SHORT_O = frozenset({"sort", "curl", "yq", "shuf", "tree", "openssl", "pandoc"})
_LONG_OUT = ("--output", "--out-file", "--output-file", "-destination")
_SED_WRITE = re.compile(r"(?:^|[;/}\d$])\s*w\s+(\S+)")


def _positionals(args: list[str]) -> list[str]:
    return [a for a in args if not a.startswith("-") and a != "<"]


def _flag_values(args: list[str], *flags: str) -> list[str]:
    """The values given to any of `flags`, written `--flag value` or `--flag=value`."""
    found = []
    for i, arg in enumerate(args):
        flag, joined, value = arg.partition("=")
        if flag.lower() in flags:
            found += [value] if joined else args[i + 1 : i + 2]
    return found


def outputs(name: str, args: list[str]) -> list[str]:
    """Files named as output arguments, whatever else the command does with its words."""
    found = _flag_values(args, *_LONG_OUT)
    if name in _SHORT_O:
        found += _flag_values(args, "-o", "-out")
        found += [a[2:] for a in args if a.startswith("-o") and len(a) > len("-o")]
    return found


def _sed(args: list[str]) -> list[str]:
    if any(a.startswith(("-i", "--in-place")) for a in args):
        return args
    return [m for a in args for m in _SED_WRITE.findall(a)]


def _tar(args: list[str]) -> list[str]:
    """An archive being made writes only itself; listing writes nothing; anything else may write any word."""
    mode = args[0].lstrip("-") if args and not args[0].startswith("--") else ""
    if "--create" in args or "c" in mode:
        at = 0 if "f" in mode else next((i for i, a in enumerate(args) if a.startswith("-") and "f" in a), None)
        return _flag_values(args, "--file") + ([] if at is None else args[at + 1 : at + 2])
    return [] if "t" in mode or "--list" in args else args


def _copy(args: list[str]) -> list[str]:
    named = _flag_values(args, "-t", "--target-directory", "-destination")
    return named or _positionals(args)[-1:]


def is_json_tool(args: list[str]) -> bool:
    return args[:2] == ["-m", "json.tool"]


def _xxd(args: list[str]) -> list[str]:
    return _positionals(args)[1:] if "-r" in args else []


def _find(args: list[str]) -> list[str]:
    return _flag_values(args, "-fprint", "-fprint0", "-fprintf")


_SHAPED = {"xxd": _xxd, "sed": _sed, "tar": _tar, "find": _find}


def _by_command(name: str, args: list[str]) -> list[str] | None:
    """What a command with a known shape writes, or None for one this does not know."""
    if name in _SHAPED:
        return _SHAPED[name](args)
    if name in READERS or name in ("", "gh"):
        return []
    if name in _COPIERS:
        return _copy(args)
    if is_json_tool(args):
        return _positionals(args[2:])[1:]
    return args if name in _PLACERS else None


def written(name: str, args: list[str]) -> tuple[list[str], list[str]]:
    """(words that must not name a protected file or folder, words that must not name a protected file)."""
    out = outputs(name, args)
    known = _by_command(name, args)
    if known is not None:
        return out + known, []
    values = [a.partition("=")[2] for a in args if "=" in a]
    return out, args + values


def assigned(words: tuple[str, ...]) -> list[str]:
    """The values set for one command through its environment (`OUT=path make`)."""
    name, _ = command_of(words)
    if not name or name in READERS:
        return []
    return [w.partition("=")[2] for w in words if ASSIGNMENT.match(w)]
