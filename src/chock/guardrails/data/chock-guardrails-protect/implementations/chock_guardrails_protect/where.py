"""Where a command runs, which folders hold the settings, and the running plugin's own folder (stdlib only)."""

from __future__ import annotations

import dataclasses
import itertools
import os
import re
from pathlib import Path

from .names import braces, can_name, resolved
from .shell import basename, unwrapped

FOLDER = ".chock"
_CHANGE = frozenset({"cd", "chdir", "pushd", "set-location", "sl"})
#: Folder changes followed on one line; past them the folder is unknown.
_MAX_CHANGES = 4
#: `.chock` as a path part anywhere in a line.
MENTION = re.compile(r"\.chock(?![\w.-])", re.IGNORECASE)
_HOME = re.compile(r"^(?:~|\$HOME\b|\$\{HOME\}|\$env:USERPROFILE\b)", re.IGNORECASE)
_PWD = re.compile(r"^(?:\$PWD\b|\$\{PWD\})")
#: The 8.3 name Windows gives `.chock`.
_SHORT_NAME = re.compile(r"chock~\d", re.IGNORECASE)
_PLUGIN_VARIABLE = re.compile(r"^\$(?:env:)?\{?\w*PLUGIN_ROOT\}?", re.IGNORECASE)


def _installed(file: str) -> str:
    """The folder of the plugin this guard runs from (`<plugin>/scripts/chock-guardrails-protect/...`), else ""."""
    for folder in Path(os.path.realpath(file)).parents:
        if folder.name == "chock-guardrails-protect" and folder.parent.name == "scripts":
            return folder.parent.parent.as_posix()
    return ""


PLUGIN = _installed(__file__)


def canonical(part: str) -> str:
    """A path part as Windows would open it: no stream name, no trailing dot or space; lower-cased."""
    if part in (".", ".."):
        return part
    if _SHORT_NAME.fullmatch(part):
        return FOLDER
    if len(part) > 2:  # noqa: PLR2004 -- a drive such as `c:` keeps its colon
        part = part.split(":", 1)[0]
    return (part.rstrip(". ") or part).lower()


def _parts(path: str) -> list[str]:
    return [canonical(p) for p in path.replace("\\", "/").split("/") if p]


def in_plugin(path: str) -> bool:
    """Whether a path lies in the running plugin's folder; only its scripts when the work itself is inside it."""
    if not PLUGIN:
        return False
    home, cwd = Path(os.path.expanduser("~")).as_posix(), Path(os.getcwd()).as_posix()
    root = f"{PLUGIN}/scripts" if home == PLUGIN or f"{cwd}/".startswith(f"{PLUGIN}/") else PLUGIN
    wanted, parts = _parts(root), _parts(path)
    return len(parts) >= len(wanted) and all(map(can_name, parts, wanted))


def settings_folder(path: str) -> bool:
    """Whether a path can name a `.chock` folder or its `state` folder; a glob for `.chock` needs one there."""
    raw = [p for p in path.split("/") if p]
    parts = [canonical(p) for p in raw]
    if parts and can_name(parts[-1], FOLDER):
        return parts[-1] == FOLDER or os.path.isdir("/" + "/".join([*raw[:-1], FOLDER]))
    return len(parts) > 1 and can_name(parts[-2], FOLDER) and can_name(parts[-1], "state")


def in_state(path: str) -> bool:
    """Whether a path can name anything under a `.chock` folder's `state`: session notes, records, any file."""
    raw = [p for p in path.split("/") if p]
    parts = [canonical(p) for p in raw]
    for i in range(len(parts) - 2):
        if not (can_name(parts[i], FOLDER) and can_name(parts[i + 1], "state")):
            continue
        if parts[i] == FOLDER or os.path.isdir("/" + "/".join([*raw[:i], FOLDER])):
            return True
    return False


@dataclasses.dataclass(frozen=True)
class Place:
    """The hook's folder, the home folder, and `here`: the folder changes made on the line."""

    cwd: str
    home: str
    #: None once the line changes to a folder that text cannot tell.
    here: str | None = ""
    changes: int = 0

    @classmethod
    def at(cls, cwd: Path) -> Place:
        return cls(str(cwd), os.path.expanduser("~"))

    @property
    def folder(self) -> str:
        return os.path.normpath(os.path.join(self.cwd, self.here or ""))

    def expand(self, word: str) -> str:
        word = _HOME.sub(lambda _: self.home, word.replace("\\", "/"))
        if PLUGIN:
            word = _PLUGIN_VARIABLE.sub(lambda _: PLUGIN, word)
        return _PWD.sub(lambda _: self.folder, word)

    def paths(self, word: str) -> list[str]:
        """The absolute paths a word can name: as written, and with links followed."""
        found = []
        for spelling in braces(self.expand(word)):
            path = os.path.normpath(os.path.join(self.folder, spelling))
            found += [path, resolved(path)]
        return found

    def moved(self, word: str) -> Place:
        """This place after changing to `word`."""
        target = self.expand(word) if word else self.home
        unknown = self.here is None or self.changes >= _MAX_CHANGES or "$" in target or "`" in target or target == "-"
        here = None if unknown else os.path.join(self.here or "", target)
        return dataclasses.replace(self, here=here, changes=min(self.changes + 1, _MAX_CHANGES))

    def after(self, words: tuple[str, ...]) -> Place:
        """The place the next segment runs in."""
        name, args, _ = unwrapped(words)
        if name not in _CHANGE:
            return self
        return self.moved(next((a for a in args if not a.startswith("-")), ""))

    def within(self, words: tuple[str, ...]) -> Place:
        """The place this segment itself runs in: `env -C`, `sudo -D` and `git -C` move it."""
        if not any(word.startswith(("-C", "-D", "--chdir")) for word in words):
            return self
        flags = {"env": ("-C", "--chdir"), "git": ("-C",), "sudo": ("-D", "--chdir")}
        wanted = {flag for word in words for flag in flags.get(basename(word), ())}
        for flag, folder in itertools.pairwise([*words, ""]):
            if flag in wanted:
                return self.moved(folder)
            if flag.partition("=")[0] in wanted and "=" in flag:
                return self.moved(flag.partition("=")[2])
        return self

    def holds(self, word: str) -> bool:
        """Whether a folder is a parent of the plugin, or of a `.chock`: its own, one above here, or the home's."""
        above = [self.folder]
        while os.path.dirname(above[-1]) != above[-1]:
            above.append(os.path.dirname(above[-1]))
        anchors = [os.path.join(d, FOLDER) for d in [*above, self.home]]
        anchors = [a for a in [*anchors, PLUGIN] if a and os.path.isdir(a)]
        for path in self.paths(word):
            if os.path.dirname(path) == path:
                continue  # the filesystem root: a destructive-command policy's case, not this guard's
            base = path.rstrip("/") + "/"
            if os.path.isdir(os.path.join(path, FOLDER)):
                return True
            if any(a.startswith(base) or resolved(a).startswith(base) for a in anchors):
                return True
        return False
