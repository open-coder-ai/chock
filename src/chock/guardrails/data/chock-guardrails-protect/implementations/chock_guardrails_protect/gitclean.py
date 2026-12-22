"""`git clean` and `git stash`: refused only where they can take what is protected. Text and disk, git never run."""

from __future__ import annotations

import os
import re
from pathlib import Path

from .words import FOLDER, GLOB, UNRESOLVED, basename, place

_VALUED = ("-C", "-c", "--git-dir", "--work-tree")
_CHANGES_FOLDER = ("-C", "-D", "--chdir", "--work-tree", "--git-dir")
_DRY_RUN = re.compile(r"-(?=[^n]*n)[dfinqxX]*|--dry-run")
#: An exclude of the whole folder, in the spellings git takes.
_WHOLE = re.compile(r"(?:\./|/|\*\*/)?\.chock(?:/\*{0,2})?", re.IGNORECASE)
_PATHSPEC = re.compile(r":(?:!|\^|\(exclude[^)]*\))(.*)")
_SHORT_E = re.compile(r"-[a-df-zA-Z]*e(.*)")
#: A larger index is not read; the settings file then counts as untracked.
_INDEX_CAP = 4 * 1024 * 1024
_LENGTH_BITS = 0xFFF


def call(words: list[str]) -> tuple[str, list[str]] | None:
    """(subcommand, its arguments) of a segment that runs git, past git's own options."""
    start = next((i for i, w in enumerate(words) if basename(w) == "git"), None)
    if start is None:
        return None
    rest = words[start + 1 :]
    while rest and rest[0].startswith("-"):
        rest = rest[2 if rest[0] in _VALUED else 1 :]
    return (rest[0], rest[1:]) if rest else ("", [])


def excluded_at(args: list[str]) -> list[int]:
    """Where the arguments tell git to leave the `.chock` folder alone."""
    found = []
    for i, word in enumerate(args):
        short = _SHORT_E.fullmatch(word)
        spec = _PATHSPEC.fullmatch(word)
        takes_next = word == "--exclude" or (short is not None and not short[1])
        if takes_next:
            if i + 1 < len(args) and _WHOLE.fullmatch(args[i + 1]):
                found += [i, i + 1]
            continue
        value = word.removeprefix("--exclude=") if word.startswith("--exclude=") else None
        value = value or (short[1] if short else None) or (spec[1] if spec else None)
        if value and _WHOLE.fullmatch(value):
            found.append(i)
    return found


def _mode(sub: str, args: list[str]) -> str | None:
    """What the command removes: untracked files (`plain`), ignored ones too (`all`), only ignored (`ignored`)."""
    flags = [a for a in args[: args.index("--") if "--" in args else len(args)] if a.startswith("-")]
    short = "".join(f[1:].split("e", 1)[0] for f in flags if not f.startswith("--"))
    if sub == "clean":
        if any(_DRY_RUN.fullmatch(f) for f in flags) and "--no-dry-run" not in flags:
            return None
        return "ignored" if "X" in short else "all" if "x" in short else "plain"
    if args and not args[0].startswith("-") and args[0] not in ("push", "save"):
        return None
    if "a" in short or any(f.startswith("--a") for f in flags):
        return "all"
    return "plain" if "u" in short or any(f.startswith("--i") for f in flags) else None


def _paths(sub: str, args: list[str]) -> list[str]:
    """The paths the command is limited to."""
    split = args.index("--") if "--" in args else len(args)
    found = list(args[split + 1 :])
    if sub == "clean":
        skip = False
        for word in args[:split]:
            short = _SHORT_E.fullmatch(word)
            if not skip and not word.startswith("-"):
                found.append(word)
            skip = not skip and (word == "--exclude" or (short is not None and not short[1]))
    return [p for p in found if not _PATHSPEC.fullmatch(p)]


def _settings(folder: str) -> tuple[list[str], str | None]:
    """The `.chock` folders here and above, up to the repository's root, and that root."""
    found = []
    for at in (folder, *map(str, Path(folder).parents)):
        if os.path.isdir(os.path.join(at, FOLDER)):
            found.append(os.path.join(at, FOLDER))
        if os.path.lexists(os.path.join(at, ".git")):
            return found, at
    return found, None


def _tracked(settings: str, root: str | None) -> bool:
    """Whether the index names the settings file; unsure (no index, a `.git` file, too large) means no."""
    if root is None:
        return False
    index = os.path.join(root, ".git", "index")
    try:
        if not os.path.isfile(index) or os.path.getsize(index) > _INDEX_CAP:
            return False
        data = Path(index).read_bytes()
    except OSError:
        return False
    name = os.path.relpath(os.path.join(settings, "guardrails.json"), root).replace(os.sep, "/").encode()
    at = data.find(name + b"\0")
    while at >= 2:  # noqa: PLR2004 -- the entry's flags, which hold the name's length, come first
        if int.from_bytes(data[at - 2 : at], "big") & _LENGTH_BITS == len(name):
            return True
        at = data.find(name + b"\0", at + 1)
    return False


def _takes(folder: str, mode: str) -> bool:
    """Whether a command of this mode run in `folder` can remove what is protected."""
    found, root = _settings(folder)
    if mode != "plain":
        return any(os.path.isdir(os.path.join(f, "state")) for f in found)
    return any(os.path.isfile(os.path.join(f, "guardrails.json")) and not _tracked(f, root) for f in found)


def _reaches(path: str, base: str) -> bool:
    """Whether a path argument is, holds or may be a `.chock` folder."""
    if UNRESOLVED.search(path) or GLOB.search(path) or ":" in path:
        return True
    real = os.path.realpath(place(path, Path(base)))
    if FOLDER in real.lower().split(os.sep) or os.path.isdir(os.path.join(real, FOLDER)):
        return True
    return any(f.startswith(real + os.sep) for f in _settings(base)[0])


def removes(words: list[str], cwd: Path, changed: list[str], *, simple: bool) -> bool:
    """Whether a segment is a clean or stash that can take what is protected, from any folder the line may be in."""
    git = call(words)
    if git is None or git[0] not in ("clean", "stash"):
        return False
    sub, args = git
    mode = _mode(sub, args)
    if mode is None:
        return False
    moved = [words[i + 1] for i, w in enumerate(words[:-1]) if w in _CHANGES_FOLDER]
    moved += [w.partition("=")[2] for w in words if w.partition("=")[0] in _CHANGES_FOLDER and "=" in w]
    if any(UNRESOLVED.search(t) or t == "-" for t in (*changed, *moved)):
        return True
    bases = [str(cwd), *(place(t, cwd) for t in (*changed, *moved))]
    paths = _paths(sub, args)
    if paths and simple:
        reached = [(p, b) for p in paths for b in bases if _reaches(p, b)]
        if not reached:
            return False
        bases += [place(p, Path(b)) for p, b in reached if not (GLOB.search(p) or ":" in p)]
    if mode != "ignored" and excluded_at(args):  # `-X` removes what an exclude names, so none protects from it
        return False
    return any(_takes(base, mode) for base in bases)
