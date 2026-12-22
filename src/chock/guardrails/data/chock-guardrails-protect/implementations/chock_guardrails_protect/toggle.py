"""Whether an agent's shell command could change a toggle file, remove it or switch a member (stdlib only)."""

from __future__ import annotations

import re
from pathlib import Path

from . import deletes, gitcmds, switch, writes
from .names import fold
from .shell import basename, readings, segments, split_redirects, unwrapped
from .targets import MENTION, NAME, PLUGIN, RECORD, SESSION, Place, in_plugin

_NAMES = (NAME, RECORD, SESSION)
#: git subcommands whose words are not themselves files to be written.
_GIT_HANDLED = frozenset(
    {"status", "diff", "log", "show", "blame", "grep", "ls-files", "add", "commit", "rev-parse",
     "checkout", "restore", "switch", "reset", "clean", "stash", "rm"}
)  # fmt: skip
#: Commands that run text this does not read word by word.
_CODE = frozenset(
    {"sh", "bash", "zsh", "dash", "ksh", "fish", "eval", "source", ".", "parallel", "python", "python3", "py",
     "node", "perl", "ruby", "php", "pwsh", "powershell", "cmd", "awk", "invoke-expression", "iex", "su",
     "script", "runuser"}
)  # fmt: skip
#: Commands whose quoted argument is itself a command line.
_SHELLS = frozenset(
    {"sh", "bash", "zsh", "dash", "ksh", "fish", "eval", "pwsh", "powershell", "cmd", "su", "script", "runuser"}
)
#: A protected name quoted with no folder before it, in code that may run inside `.chock`.
_BARE = re.compile(r"""['"](?:guardrails\.(?:json|sha256)|guardrails-session-[^'"/]*)['"]""", re.IGNORECASE)
#: Text that a name fragment held in a variable or an escape could complete into a protected path.
_EXPANDED = re.compile(r"\$|`")
#: Fragments a protected name can be assembled from; a write that expands a variable next to one is refused.
_FRAGMENTS = ("guard", "rails", "sha256")


def _written(words: tuple[str, ...], place: Place) -> tuple[list[str], list[str]] | None:
    """What one segment writes (see `writes.written`), or None for a git command that is refused outright."""
    name, args, _ = unwrapped(words)
    plain, redirected = split_redirects(args)
    if name == "git":
        if gitcmds.refused(plain, place):
            return None
        sub = next((a.lower() for a in plain if not a.startswith("-")), "")
        any_kind, files = writes.outputs(name, plain), [] if sub in _GIT_HANDLED else plain
    else:
        any_kind, files = writes.written(name, plain)
    any_kind = [*any_kind, *redirected, *split_redirects(words)[1]]
    return any_kind, [*files, *writes.assigned(words)]


def _inside_plugin(word: str, place: Place) -> bool:
    return any(in_plugin(path) for path in place.paths(word))


def _runs_plugin(words: tuple[str, ...], place: Place) -> bool:
    """Whether a segment's command is itself a file of the plugin: the client runs those, an agent never does."""
    name = unwrapped(words)[0]
    return any(basename(w) == name and ("/" in w or "\\" in w) and _inside_plugin(w, place) for w in words)


def _writes_protected(words: tuple[str, ...], place: Place, *, assemblable: bool) -> bool:
    """Whether a segment writes a protected path, or one only expansion can tell on a line that could make it."""
    found = _written(words, place)
    if found is None or _runs_plugin(words, place):
        return True
    any_kind, files = found
    if assemblable and any(_EXPANDED.search(word) for word in [*any_kind, *files]):
        return True
    if any(place.kind(word) for word in any_kind):
        return True
    return any(place.kind(word) == "file" for word in files if " " not in word)


def _runs_code(lines: tuple[tuple[str, ...], ...]) -> bool:
    for words in lines:
        name, args, fed = unwrapped(words)
        if (name in _CODE and not writes.is_json_tool(args)) or (fed and name in ("cp", "mv", "tee", "ln")):
            return True
    return False


def _walk_refused(command: str, place: Place) -> bool:
    """Each segment in turn, following `cd`, and the command lines quoted to a shell."""
    lowered = fold(command)
    assemblable = bool(MENTION.search(command)) and any(fragment in lowered for fragment in _FRAGMENTS)
    for words in segments(command):
        if _writes_protected(words, place, assemblable=assemblable):
            return True
        change = deletes.change_of(words)
        if change is not None:
            place = place.moved(change)
        name, args, _ = unwrapped(words)
        if name in _SHELLS and any(_view_refused(w, place) for w in args if " " in w):
            return True
    return False


def _view_refused(command: str, place: Place) -> bool:
    """`refuses` for one reading of the line."""
    if switch.refused(command) or deletes.refused(command, place) or _walk_refused(command, place):
        return True
    if PLUGIN and _runs_code(segments(command)) and any(_inside_plugin(t, place) for t in deletes.literals(command)):
        return True
    lowered = fold(command)
    named = bool(MENTION.search(command)) and any(n in lowered for n in _NAMES)
    if not (named or _BARE.search(command)):
        return False
    return "$(" in command or "`" in command or _runs_code(segments(command))


def refuses(command: str, cwd: Path) -> bool:
    """Whether an agent's shell command could write a toggle file, delete the state or switch a member.

    Text only: a name built by code (`chr`, base64, `reverse`, `replace`), read from a file or the environment,
    or written into a script that runs later is not seen.
    """
    place = Place.at(cwd)
    return any(_view_refused(view, place) for view in readings(command))
