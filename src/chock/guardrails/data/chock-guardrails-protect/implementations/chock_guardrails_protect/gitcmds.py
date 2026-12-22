"""Which git commands would rewrite or remove the protected files (stdlib only).

Read from the text and from what exists on disk; git itself is never run. `reset --hard`, a plain `stash` and
`checkout .` / `restore .` pass: whether they would discard a change to a tracked settings file is not in the text.
"""

from __future__ import annotations

import os

from .targets import FOLDER, NAME, Place

_GLOBAL_VALUED = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace"})
_VALUED = frozenset({"-s", "--source", "-b", "-B", "-m", "--message", "-e", "--exclude"})
_STASHING = frozenset({"push", "save"})
#: Pathspecs that leave a folder out.
_EXCLUDING = (":!", ":^", ":(exclude)")


def _parse(args: list[str], place: Place) -> tuple[str, list[str], Place]:
    """(subcommand, its arguments, where git runs)."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] == "-C" and i + 1 < len(args):
            place = place.moved(args[i + 1])
        i += 2 if args[i] in _GLOBAL_VALUED else 1
    return (args[i].lower(), args[i + 1 :], place) if i < len(args) else ("", [], place)


def _split(args: list[str]) -> tuple[list[str], list[str]]:
    """(the pathspecs, the patterns excluded with `-e`)."""
    specs, excluded, flag = [], [], ""
    for arg in args:
        if flag:
            excluded += [arg] if flag in ("-e", "--exclude") else []
            flag = ""
        elif arg in _VALUED:
            flag = arg
        elif arg.startswith("--exclude="):
            excluded.append(arg.partition("=")[2])
        elif not arg.startswith("-"):
            specs.append("." if arg == ":/" else arg)
    return specs, excluded


def _short_flags(args: list[str]) -> str:
    return "".join(a[1:] for a in args if a.startswith("-") and not a.startswith("--"))


def _left_out(specs: list[str], excluded: list[str]) -> bool:
    patterns = [*excluded, *(s[len(x) :] for s in specs for x in _EXCLUDING if s.startswith(x))]
    return any(p.strip("/").lower() == FOLDER for p in patterns)


def _settings_under(place: Place, specs: list[str]) -> bool:
    """Whether a settings file exists in a folder the pathspecs reach."""
    return any(os.path.isfile(os.path.join(path, FOLDER, NAME)) for spec in specs for path in place.paths(spec))


def _root(place: Place) -> str:
    """The repository's top folder, or where the command runs when none is found."""
    folder = place.folder
    while not os.path.exists(os.path.join(folder, ".git")):
        if os.path.dirname(folder) == folder:
            return place.folder
        folder = os.path.dirname(folder)
    return folder


def _cleans(args: list[str], place: Place) -> bool:
    flags = _short_flags(args)
    if "n" in flags or "--dry-run" in args or not ("f" in flags or "--force" in args):
        return False
    specs, excluded = _split(args)
    # with -X an `-e` pattern counts as ignored, so it is removed rather than kept
    if _left_out(specs, [] if "X" in flags else excluded):
        return False
    reached = [s for s in specs if not s.startswith(_EXCLUDING)] or ["."]
    return _settings_under(place, reached)


def _stashes(args: list[str], place: Place) -> bool:
    action = next((a for a in args if not a.startswith("-")), "")
    if action and action not in _STASHING:
        return False
    specs, _ = _split([a for a in args if a != action])
    if any(place.kind(s) for s in specs if not s.startswith(_EXCLUDING)):
        return True
    flags = _short_flags(args)
    if not ("u" in flags or "a" in flags or "--include-untracked" in args or "--all" in args):
        return False
    if _left_out(specs, []):
        return False
    reached = [s for s in specs if not s.startswith(_EXCLUDING)] or [_root(place)]
    return _settings_under(place, reached)


def refused(args: list[str], place: Place) -> bool:
    """Whether `git <args>` would rewrite or remove the protected files."""
    sub, rest, place = _parse(args, place)
    if place.here is None:
        return False
    if sub in ("checkout", "restore", "switch"):
        return any(place.kind(s) for s in _split(rest)[0])
    if sub == "clean":
        return any(place.kind(s) for s in _split(rest)[0]) or _cleans(rest, place)
    return sub == "stash" and _stashes(rest, place)
