"""Which shell commands would delete or move the folder holding the toggle record (stdlib only)."""

from __future__ import annotations

import posixpath
import re
from pathlib import Path

from .names import fold, holds_state, real_path
from .shell import READERS, _basenames, _command

#: Commands that remove or move what they name.
DELETERS = frozenset(
    {"rm", "rmdir", "rd", "del", "erase", "unlink", "shred", "remove-item", "ri", "mv", "move", "move-item",
     "ren", "rename", "rename-item"}
)  # fmt: skip
CHANGE_FOLDER = frozenset({"cd", "chdir", "pushd", "set-location", "sl"})
#: Shells whose quoted argument is itself a command line.
SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh", "fish", "eval", "pwsh", "powershell", "cmd"})
INTERPRETERS = frozenset({"python", "python3", "py", "node", "perl", "ruby", "php"})
_DELETE_CALL = re.compile(
    r"rmtree|rmsync|rmdir|removedirs|unlink|\b(?:remove|rename|replace|move)\w*\s*\(", re.IGNORECASE
)
#: Quoted literals, each quote kind read on its own so that one nested in the other is found.
_LITERALS = (re.compile(r"'([^'\n]*)'"), re.compile(r'"([^"\n]*)"'))


def _reaches_state(token: str, here: str, cwd: Path) -> bool:
    """Whether a word, read from the folder `here`, holds the toggle record and the session bindings."""
    path = posixpath.join(here, fold(token))
    return holds_state(fold(path)) or holds_state(real_path(path, cwd))


def _deletes_state(segments: list[list[str]], cwd: Path) -> bool:
    """Whether a segment removes or moves a `.chock` or `.chock/state` folder, following `cd` on the line."""
    here = ""
    for words in segments:
        name, args = _command(words)
        if name in CHANGE_FOLDER:
            target = next((a for a in args if not a.startswith("-")), "")
            here = posixpath.join(here, fold(target))
            continue
        base = _basenames(words)
        finds = "find" in base and ("-delete" in base or not DELETERS.isdisjoint(base))
        if name in READERS or not (finds or not DELETERS.isdisjoint(base)):
            continue
        # xargs takes its paths from earlier on the line
        named = [w for s in segments for w in s] if "xargs" in base else args
        if any(_reaches_state(t, here, cwd) for t in named):
            return True
    return False


def _calls_delete_state(command: str, segments: list[list[str]], cwd: Path) -> bool:
    """Whether an interpreter's text calls a delete or move and quotes the state folder."""
    if not any(_command(s)[0] in INTERPRETERS for s in segments) or not _DELETE_CALL.search(command):
        return False
    literals = [text for pattern in _LITERALS for text in pattern.findall(command)]
    split = {".chock", "state"} <= {fold(t) for t in literals}
    return split or any(_reaches_state(t, "", cwd) for t in literals)
