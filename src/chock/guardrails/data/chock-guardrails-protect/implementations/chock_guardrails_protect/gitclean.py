"""`git clean` and `git stash`: refused only where they can take what is protected. Text and disk, git never run."""

from __future__ import annotations

import fnmatch
import functools
import os
import re
from pathlib import Path

from .words import FOLDER, GLOB, UNRESOLVED, basename, place

#: Global options that point git at another repository, index or tree: the disk here says nothing about it.
_FOREIGN = ("--git-dir", "--work-tree", "--namespace", "--attr-source", "--config-env")
_VALUED = ("-C", "-c", *_FOREIGN)
_MOVES = ("-C", "-D", "--chdir")
#: Commands after which the index on disk no longer says what a later clean will find.
_STALING = frozenset({"read-tree", "reset", "rm", "update-index"})
_DRY_RUN = re.compile(r"-(?=[^n]*n)[dfinqxX]*|--dry(?:-r(?:un?)?)?")
#: An exclude of the whole folder, in the spellings git takes.
_WHOLE = re.compile(r"(?:\./|/|\*\*/)?\.chock(?:/\*{0,2})?", re.IGNORECASE)
_PATHSPEC = re.compile(r":(?:!|\^|\(exclude[^)]*\))(.*)")
_SHORT_E = re.compile(r"-[a-df-zA-Z]*e(.*)")
#: A bracket expression or an escape in an ignore pattern, read as "any run": it can then only match more.
_LOOSE = re.compile(r"\\.|\[.*\]")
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


def stales(words: list[str]) -> bool:
    git = call(words)
    return git is not None and git[0] in _STALING


def _parse(args: list[str]) -> tuple[list[str], list[tuple[str, list[int]]], list[str]]:
    """(options, (excluded value, where it stands), operands), an exclude's value never read as an option."""
    options, excludes, operands = [], [], []
    i, only_paths = 0, False
    while i < len(args):
        word, spec = args[i], _PATHSPEC.fullmatch(args[i])
        short = None if only_paths else _SHORT_E.fullmatch(word)
        if spec:
            excludes.append((spec[1], [i]))
        elif only_paths or not word.startswith("-"):
            operands.append(word)
        elif word == "--":
            only_paths = True
        elif word == "--exclude" or (short and not short[1]):
            excludes.append(("".join(args[i + 1 : i + 2]), [i, i + 1]))
            options.append(word)
            i += 1
        elif word.startswith("--exclude=") or short:
            excludes.append((short[1] if short else word.partition("=")[2], [i]))
            options.append(word)
        else:
            options.append(word)
        i += 1
    return options, excludes, operands


def excluded_at(args: list[str]) -> list[int]:
    """Where the arguments tell git to leave the `.chock` folder alone; a negated exclude voids them all."""
    excludes = _parse(args)[1]
    if any(value.startswith("!") for value, _ in excludes):
        return []
    return [i for value, at in excludes if _WHOLE.fullmatch(value) for i in at]


def without_excludes(words: list[str]) -> list[str]:
    """A segment's words, less where `git clean` or `git stash` is told to leave `.chock` alone."""
    git = call(words)
    if not git or git[0] not in ("clean", "stash"):
        return words
    offset, skipped = len(words) - len(git[1]), set(excluded_at(git[1]))
    return [w for i, w in enumerate(words) if i - offset not in skipped]


def _mode(sub: str, args: list[str]) -> str | None:
    """What the command removes: untracked files (`plain`), ignored ones too (`all`), only ignored (`ignored`)."""
    options = _parse(args)[0]
    short = "".join(f[1:].split("e", 1)[0] for f in options if not f.startswith("--"))
    if sub == "clean":
        if any(_DRY_RUN.fullmatch(f) for f in options) and not any(f.startswith("--no-d") for f in options):
            return None
        return "ignored" if "X" in short else "all" if "x" in short else "plain"
    if args and not args[0].startswith("-") and args[0] not in ("push", "save"):
        return None
    if "a" in short or any(f.startswith("--a") for f in options):
        return "all"
    return "plain" if "u" in short or any(f.startswith("--i") for f in options) else None


@functools.lru_cache(maxsize=256)
def _settings(folder: str) -> tuple[tuple[str, ...], str | None]:
    """The `.chock` folders here and above, up to the repository's root, and that root."""
    found = []
    for at in (folder, *map(str, Path(folder).parents)):
        if os.path.isdir(os.path.join(at, FOLDER)):
            found.append(os.path.join(at, FOLDER))
        if os.path.lexists(os.path.join(at, ".git")):
            return tuple(found), at
    return tuple(found), None


def _git_folder(root: str) -> str:
    """The folder that holds this work tree's index: `.git`, or the one a linked worktree's `.git` file names."""
    git = os.path.join(root, ".git")
    if os.path.isfile(git):
        git = os.path.join(root, Path(git).read_text(encoding="utf-8").removeprefix("gitdir:").strip())
    return git


@functools.lru_cache(maxsize=16)
def _ignore_lines(root: str, path: str) -> tuple[tuple[str, str], ...] | None:
    """(folder, line) of each ignore file git reads for `path`, lowest precedence first; None where unsure."""
    parts = path.split("/")
    folders = ["", *("/".join(parts[:i]) + "/" for i in range(1, len(parts)))]
    found: list[tuple[str, str]] = []
    try:
        git = _git_folder(root)
        common = os.path.join(git, "commondir")  # a linked worktree shares the main one's exclude file
        if os.path.isfile(common):
            git = os.path.join(git, Path(common).read_text(encoding="utf-8").strip())
        files = [("", os.path.join(git, "info", "exclude"))]
        files += [(folder, os.path.join(root, folder, ".gitignore")) for folder in folders]
        for folder, file in files:
            if not os.path.lexists(file):
                continue
            linked = file.endswith(".gitignore") and os.path.islink(file)  # git does not follow one
            if linked or os.path.getsize(file) > _INDEX_CAP:
                return None
            # Git's lines end at a newline only; it drops a BOM, a CR before the newline and trailing spaces.
            for raw in Path(file).read_bytes().decode("utf-8-sig").split("\n"):
                line = raw.removesuffix("\r").split("\0")[0].rstrip(" ")
                if line.startswith("!") and (FOLDER in line or folder.endswith(FOLDER + "/")):
                    return None
                found.append((folder, line))
    except (OSError, ValueError):
        return None
    return tuple(found)


def _may_match(pattern: str, path: str) -> bool:
    """Whether an ignore pattern can match a path under its file's folder; errs towards yes."""
    body = pattern.removesuffix("/")
    wanted = body.removeprefix("/").split("/") if "/" in body else ["**", body]
    parts = path.casefold().split("/")
    reached = {0}  # how many of the path's parts the segments so far can have used
    for segment in wanted:
        if segment == "**":
            reached = set(range(min(reached, default=len(parts) + 1), len(parts) + 1))
        else:
            loose = _LOOSE.sub("*", segment).casefold()
            reached = {i + 1 for i in reached if i < len(parts) and fnmatch.fnmatchcase(parts[i], loose)}
    return len(parts) in reached


def _kept(level: str, lines: tuple[tuple[str, str], ...]) -> bool:
    """Whether a top line ignores `level` and no line that outranks it can re-include it."""
    kept = False
    for folder, line in lines:
        if line.startswith("!"):
            if level.startswith(folder) and _may_match(line[1:], level[len(folder) :]):
                kept = False
        elif not folder and line.removeprefix("/").removesuffix("/") == level:
            kept = True
    return kept


@functools.lru_cache(maxsize=64)
def _ignored(state: str, root: str | None) -> bool:
    """Whether git leaves a state folder alone: its own `.gitignore`, or a line at the top for it or its `.chock`."""
    if os.path.isfile(os.path.join(state, ".gitignore")):
        return True
    if root is None:
        return False
    path = os.path.relpath(state, root).replace(os.sep, "/")
    lines = _ignore_lines(root, path)
    return lines is not None and any(_kept(level, lines) for level in (path, path.removesuffix("/state")))


@functools.lru_cache(maxsize=64)
def _tracked(file: str, root: str | None) -> bool:
    """Whether the index names a file; unsure (no index, too large, prefix-compressed names) means no."""
    if root is None:
        return False
    try:
        index = os.path.join(_git_folder(root), "index")
        if not os.path.isfile(index) or os.path.getsize(index) > _INDEX_CAP:
            return False
        data = Path(index).read_bytes()
    except (OSError, ValueError):
        return False
    name = os.path.relpath(file, root).replace(os.sep, "/").encode()
    at = data.find(name + b"\0")
    while at >= 2:  # noqa: PLR2004 -- the entry's flags, which hold the name's length, come first
        if int.from_bytes(data[at - 2 : at], "big") & _LENGTH_BITS == len(name):
            return True
        at = data.find(name + b"\0", at + 1)
    return False


def _takes(folder: str, mode: str, *, stale: bool) -> bool:
    """Whether a command of this mode run in `folder` can remove what is protected."""
    found, root = _settings(folder)
    states = [os.path.join(f, "state") for f in found if os.path.isdir(os.path.join(f, "state"))]
    if mode != "plain" or not all(_ignored(s, root) for s in states):
        return bool(states)
    files = [os.path.join(f, name) for f in found for name in ("guardrails.json", "chock-log.json")]
    return any(os.path.isfile(f) and (stale or not _tracked(f, root)) for f in files)


@functools.lru_cache(maxsize=1024)
def _reaches(path: str, base: str) -> bool:
    """Whether a path argument is, holds or may be a `.chock` folder."""
    if UNRESOLVED.search(path) or GLOB.search(path) or ":" in path:
        return True
    real = os.path.realpath(place(path, Path(base)))
    if FOLDER in real.lower().split(os.sep) or os.path.isdir(os.path.join(real, FOLDER)):
        return True
    return any(f.startswith(real + os.sep) for f in _settings(base)[0])


def _elsewise(sub: str, args: list[str], bases: list[str]) -> bool:
    """A clean or stash run in every submodule, or a work tree removed that holds what is protected."""
    if sub == "submodule":
        return "foreach" in args and re.search(r"\b(?:clean|stash)\b", " ".join(args)) is not None
    paths = [a for a in args[1:] if not a.startswith("-")]
    return args[:1] == ["remove"] and any(_reaches(p, b) for p in paths for b in bases)


def removes(words: list[str], folders: list[str], *, unknown: bool, simple: bool, stale: bool) -> bool:
    """Whether a segment is a clean or stash that can take what is protected, from any folder the line may be in."""
    git = call(words)
    if git is None or git[0] not in ("clean", "stash", "submodule", "worktree"):
        return False
    sub, args = git
    moved = [words[i + 1] for i, w in enumerate(words[:-1]) if w in _MOVES]
    moved += [w.partition("=")[2] for w in words if w.partition("=")[0] in _MOVES and "=" in w]
    bases = [*folders, *(place(t, Path(folders[0])) for t in moved)]
    if sub in ("submodule", "worktree"):
        return _elsewise(sub, args, bases)
    mode = _mode(sub, args)
    foreign = any(w.partition("=")[0] in _FOREIGN or w.startswith("core.worktree") for w in words)
    if mode is None or unknown or foreign or any(UNRESOLVED.search(t) for t in moved):
        return mode is not None
    options, _, operands = _parse(args)
    paths = operands if sub == "clean" else args[args.index("--") + 1 :] if "--" in args and options else []
    if paths and simple:
        reached = [(p, b) for p in paths for b in bases if _reaches(p, b)]
        if not reached:
            return False
        bases += [place(p, Path(b)) for p, b in reached if not (GLOB.search(p) or ":" in p)]
    if mode != "ignored" and excluded_at(args):  # `-X` removes what an exclude names, so none protects from it
        return False
    return any(_takes(base, mode, stale=stale) for base in dict.fromkeys(bases))
