"""Refusals added on top of the floor: deletes of the settings folders, git removals, the plugin itself (stdlib only)."""

from __future__ import annotations

import fnmatch
import itertools
import os
import re

from . import state
from .reads import is_read
from .shell import basename, segments, split_redirects, unwrapped
from .switch import is_interpreter, literals
from .where import FOLDER, MENTION, PLUGIN, Place, in_plugin, settings_folder

_DELETERS = frozenset(
    {"rm", "rmdir", "rd", "del", "erase", "unlink", "shred", "remove-item", "ri", "mv", "move", "move-item",
     "ren", "rename", "rename-item", "trash", "trash-put"}
)  # fmt: skip
_MOVERS = frozenset({"mv", "move", "move-item", "ren", "rename", "rename-item", "trash", "trash-put"})
#: Can leave a file or a link where the state folder belongs.
_PLACERS = frozenset(
    {"ln", "touch", "mkfifo", "mknod", "truncate", "tee", "new-item", "ni", "set-content", "add-content",
     "out-file", "cp", "mv", "gh"}
)  # fmt: skip
_EVERYTHING = frozenset({"*", "**", ".*"})
_NAMES = (FOLDER, "state", "guardrails.json", "guardrails.sha256", "guardrails-session-x.json")
_RECURSIVE = re.compile(r"-[a-z]*r[a-z]*|--recursive|-recurse|/s", re.IGNORECASE)
_DELETE_CALL = re.compile(
    r"rmtree|rmsync|rmdir|removedirs|unlink|\brm_\w+|remove_(?:dir|entry)|delete\b"
    r"|\b(?:remove|rename|replace|move)\w*\s*\(",
    re.IGNORECASE,
)
_TREE_CALL = re.compile(r"rmtree|rmsync|\brm_r|remove_(?:dir|entry)|::delete", re.IGNORECASE)
_DOT_DELETE = re.compile(r"\)\s*\.delete\(", re.IGNORECASE)
_GIT_VALUED = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace"})
_EXCLUDING = (":!", ":^", ":(exclude)")


def _unknown(word: str, place: Place) -> bool:
    expanded = place.expand(word)
    return "$" in expanded or "`" in expanded


def _is_settings(word: str, place: Place) -> bool:
    return any(settings_folder(path) or in_plugin(path) for path in place.paths(word))


def _takes_settings(word: str, place: Place, *, tree: bool) -> bool:
    """Whether deleting `word` can take a settings folder with it; `tree` for a recursive delete or a move."""
    if _is_settings(word, place):
        return True
    head, slash, tail = place.expand(word).rstrip("/").rpartition("/")
    if tail not in _EVERYTHING:
        return tree and place.holds(word)
    parent = head or ("/" if slash else ".")
    if place.here is None:
        return tree
    return _is_settings(parent, place) or (tree and place.holds(parent))


def _targets(args: list[str]) -> list[str]:
    found = []
    for arg in split_redirects(args)[0]:
        _, joined, value = arg.partition(":")
        if arg.startswith("-"):
            found += [value] if joined and value else []
        elif not re.fullmatch(r"/[a-zA-Z]", arg):
            found.append(arg)
    return found


def _find_takes(args: list[str], place: Place) -> bool:
    """`find ... -delete` or `-exec rm`: from a settings folder, or from a parent with a name that can match."""
    if not ("-delete" in args or any(basename(a) in _DELETERS for a in args)):
        return False
    starts = []
    for arg in args:
        if arg.startswith(("-", "(", "!")):
            break
        starts.append(arg)
    names = [args[i + 1].lower() for i, a in enumerate(args[:-1]) if a in ("-name", "-iname")]
    matching = not names or any(fnmatch.fnmatchcase(b, n) for n in names for b in _NAMES)
    return any(_is_settings(s, place) or (matching and place.holds(s)) for s in starts or ["."])


def _lists_hidden(command: str, place: Place) -> bool:
    """Whether the line lists hidden entries (`ls -a`, `-Force`, `.*`) of a folder that holds the settings."""
    for words in segments(command):
        name, args, _ = unwrapped(words)
        flags = [a.lower() for a in args if a.startswith("-")]
        hidden = (name == "ls" and any("a" in f for f in flags if not f.startswith("--"))) or (
            name in ("get-childitem", "gci", "dir") and "-force" in flags
        )
        if (hidden and place.holds(next((a for a in args if not a.startswith("-")), "."))) or (
            ".*" in words and place.holds(".")
        ):
            return True
    return False


def _deletes(words: tuple[str, ...], place: Place, command: str) -> bool:
    name, args, fed = unwrapped(words)
    if name in ("git", "gio") and args[:1] in (["rm"], ["mv"], ["trash"]):
        name, args = args[0], args[1:]
    if name == "find":
        return not is_read(words) and _find_takes(args, place)
    if name not in _DELETERS:
        return False
    targets = _targets(args)
    if name in ("mv", "move", "move-item") and len(targets) > 1:
        targets = targets[:-1]
    if fed or not targets or any(_unknown(t, place) for t in targets):
        if MENTION.search(command) or _lists_hidden(command, place):
            return True
        if fed or not targets:
            return False
    tree = name in _MOVERS or any(_RECURSIVE.fullmatch(a) for a in args)
    return any(_takes_settings(t, place, tree=tree) for t in targets if not _unknown(t, place))


def _empties(words: tuple[str, ...], place: Place) -> bool:
    """A sync, a mirror, a moving zip or a download that can empty or replace a settings folder."""
    name, args, _ = unwrapped(words)
    paths = [a for a in args if not a.startswith("-")]
    if name == "rsync" and any(a.startswith(("--delete", "--del")) for a in args) and paths:
        return place.holds(paths[-1]) or _is_settings(paths[-1], place)
    if name == "robocopy" and any(a.lower() in ("/mir", "/purge", "/move") for a in args):
        return any(place.holds(p) or _is_settings(p, place) for p in paths if not p.startswith("/"))
    if name == "zip" and any(a.startswith("-") and "m" in a for a in args):
        return any(_is_settings(p, place) or place.holds(p) for p in paths[1:])
    if name == "gh":
        return any(a in ("-D", "--dir") and _is_settings(b, place) for a, b in itertools.pairwise(args))
    return False


def _replaces_state(words: tuple[str, ...], place: Place) -> bool:
    """A file or a link put where the state folder belongs."""
    name, args, _ = unwrapped(words)
    plain, redirected = split_redirects(words)
    written = [*redirected, *(split_redirects(args)[0] if name in _PLACERS else [])]
    return any(
        path.replace("\\", "/").lower().endswith(f"/{FOLDER}/state") for w in written for path in place.paths(w)
    ) and bool(plain or redirected)


def _outputs(words: tuple[str, ...]) -> list[str]:
    """Files named as output arguments, even by a command that otherwise only reads."""
    name, args, _ = unwrapped(words)
    found = []
    for flag, value in itertools.pairwise(args):
        found += [value] if flag in ("--output", "-o") and (name != "grep" or flag != "-o") else []
    found += [a.partition("=")[2] for a in args if a.startswith("--output=")]
    if name == "xxd" and "-r" in args:
        found += [a for a in args if not a.startswith("-")][1:]
    return found


def _output_refused(word: str, place: Place) -> bool:
    """Whether an output argument is a settings file, a settings folder or a file of the plugin."""
    if _is_settings(word, place):
        return True
    parts = (path.lower().split("/") for path in place.paths(word))
    return any(FOLDER in p and p[-1].startswith("guardrails") for p in parts)


def _plugin_use(words: tuple[str, ...], place: Place) -> bool:
    """A change to the running plugin's folder, or a run of anything in it; reading it passes."""
    if not PLUGIN:
        return False
    inside = [w for w in words if any(in_plugin(p) for p in place.paths(w.rpartition("=")[2]))]
    redirected = split_redirects(words)[1]
    if any(w in inside for w in redirected):
        return True
    if not inside or is_read(words):
        return False
    name, args, _ = unwrapped(words)
    paths = [a for a in args if not a.startswith("-")]
    return not (name in ("cp", "rsync", "tar") and paths and paths[-1] not in inside)


def _fed_from_plugin(command: str, place: Place) -> bool:
    """`xargs` running more than a reader on a line that lists the plugin's files."""
    lines = segments(command)
    if not PLUGIN or not any(unwrapped(s)[2] and not is_read(s) for s in lines):
        return False
    return any(in_plugin(p) for words in lines for w in words for p in place.paths(w))


def _git_parts(args: list[str], place: Place) -> tuple[str, list[str], Place]:
    """(subcommand, its arguments, where git runs)."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] == "-C" and i + 1 < len(args):
            place = place.moved(args[i + 1])
        i += 2 if args[i] in _GIT_VALUED else 1
    return (args[i].lower(), args[i + 1 :], place) if i < len(args) else ("", [], place)


def _rewrites(words: tuple[str, ...], place: Place) -> bool:
    """`git checkout`, `restore`, `clean` or `stash` given a settings folder or file as a path."""
    name, args, _ = unwrapped(words)
    if name != "git":
        return False
    sub, rest, place = _git_parts(args, place)
    if sub not in ("checkout", "restore", "switch", "clean", "stash"):
        return False
    paths = [b for a, b in zip(["", *rest], rest, strict=False) if not b.startswith("-") and a not in ("-e", "-m")]
    return any(_output_refused(path, place) for path in paths)


def _removes_untracked(words: tuple[str, ...], place: Place) -> bool:
    """`git clean -f` or `git stash -u` where a settings file exists and the command does not leave it out."""
    name, args, _ = unwrapped(words)
    if name != "git":
        return False
    sub, rest, place = _git_parts(args, place)
    flags = "".join(a[1:] for a in rest if a.startswith("-") and not a.startswith("--"))
    if sub == "clean":
        if "n" in flags or "--dry-run" in rest or not ("f" in flags or "--force" in rest):
            return False
    elif sub != "stash" or not ("u" in flags or "a" in flags or {"--include-untracked", "--all"} & set(rest)):
        return False
    given = [b for a, b in itertools.pairwise(rest) if a in ("-e", "--exclude")]
    specs = [a for a in rest if not a.startswith("-") and a not in given and a not in ("push", "save")]
    # with -X an `-e` pattern counts as ignored, so it is removed rather than kept
    excluded = [] if "X" in flags else given
    excluded += [s[len(x) :] for s in specs for x in _EXCLUDING if s.startswith(x)]
    if any(p.strip("/").lower() == FOLDER for p in excluded):
        return False
    root = place.folder
    while sub == "stash" and not os.path.exists(os.path.join(root, ".git")) and os.path.dirname(root) != root:
        root = os.path.dirname(root)
    reached = [s for s in specs if not s.startswith(_EXCLUDING)] or [root if sub == "stash" else "."]
    return any(os.path.isfile(os.path.join(p, FOLDER, "guardrails.json")) for s in reached for p in place.paths(s))


def _code_takes(command: str, place: Place) -> bool:
    """A delete or move called from code, with a quoted settings folder or a parent of one."""
    if _DOT_DELETE.search(command) and MENTION.search(command):
        return True
    if not _DELETE_CALL.search(command):
        return False
    if not ("::" in command or any(is_interpreter(unwrapped(s)[0]) for s in segments(command))):
        return False
    found = literals(command)
    if {FOLDER, "state"} <= {t.lower() for t in found} or any(_is_settings(t, place) for t in found if t):
        return True
    return bool(_TREE_CALL.search(command)) and any(t and " " not in t and place.holds(t) for t in found)


def _code_in_plugin(command: str, place: Place) -> bool:
    """Code run on the line that quotes a path inside the plugin."""
    if not PLUGIN or not any(is_interpreter(unwrapped(s)[0]) for s in segments(command)):
        return False
    return any(t and any(in_plugin(p) for p in place.paths(t)) for t in literals(command))


def refused(command: str, place: Place) -> bool:
    """Whether a reading of the line does any of what is added on top of the floor."""
    if _code_takes(command, place) or _code_in_plugin(command, place) or state.refused(command, place):
        return True
    if _fed_from_plugin(command, place):
        return True
    for words in segments(command):
        here = place.within(words)
        if (
            _deletes(words, here, command)
            or _empties(words, here)
            or _replaces_state(words, here)
            or _rewrites(words, place)
            or _removes_untracked(words, place)
            or _plugin_use(words, here)
            or any(_output_refused(word, here) for word in _outputs(words))
        ):
            return True
        place = place.after(words)
    return False
