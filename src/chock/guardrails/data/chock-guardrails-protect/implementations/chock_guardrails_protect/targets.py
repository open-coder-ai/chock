"""Which paths are protected, and which folders hold them (stdlib only)."""

from __future__ import annotations

import dataclasses
import functools
import os
import re
from pathlib import Path

from .names import braces, can_name

FOLDER = ".chock"
NAME = "guardrails.json"
#: The sha256 `chock bundle` records of the file it wrote, under `.chock/state/`: protected as the file is.
RECORD = "guardrails.sha256"
SESSION = "guardrails-session-"  # a session's binding to the toggle files it saw, in `.chock/state/`
_SESSION_SAMPLE = f"{SESSION}x.json"
_FOLDERS = ((FOLDER,), (FOLDER, "state"))
_FILES = ((FOLDER, NAME), (FOLDER, "state", RECORD), (FOLDER, "state", _SESSION_SAMPLE))
#: Every protected basename, for a search that selects by name.
BASENAMES = (FOLDER, "state", NAME, RECORD, _SESSION_SAMPLE)
#: A trailing path part that stands for everything in the folder before it.
EVERYTHING = frozenset({"*", "**", ".*"})
#: `.chock` as a path part anywhere in a line.
MENTION = re.compile(r"\.chock(?![\w.-])", re.IGNORECASE)
_HOME = re.compile(r"^(?:~|\$HOME\b|\$\{HOME\}|\$env:USERPROFILE\b)", re.IGNORECASE)
_PWD = re.compile(r"^(?:\$PWD\b|\$\{PWD\})")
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
    if len(part) > 2:  # noqa: PLR2004 -- a drive such as `c:` keeps its colon
        part = part.split(":", 1)[0]
    return (part.rstrip(". ") or part).lower()


def _ends_in(parts: list[str], pattern: tuple[str, ...]) -> bool:
    if len(parts) < len(pattern):
        return False
    tail = parts[-len(pattern) :]
    if pattern[-1] == _SESSION_SAMPLE and tail[-1].startswith(SESSION):
        tail = [*tail[:-1], _SESSION_SAMPLE]
    return all(can_name(part, wanted) for part, wanted in zip(tail, pattern, strict=True))


def in_plugin(path: str) -> bool:
    """Whether a path lies in the running plugin's folder; only its scripts when the work itself is inside it."""
    if not PLUGIN:
        return False
    home, cwd = Path(os.path.expanduser("~")).as_posix(), Path(os.getcwd()).as_posix()
    root = f"{PLUGIN}/scripts" if home == PLUGIN or f"{cwd}/".startswith(f"{PLUGIN}/") else PLUGIN
    wanted = [canonical(p) for p in root.split("/") if p]
    return [canonical(p) for p in path.replace("\\", "/").split("/") if p][: len(wanted)] == wanted


def protected(path: str) -> str | None:
    """Whether a path can name a protected one: "file", "folder" or None.

    A glob that would have to stand for `.chock` itself counts only where that folder exists.
    """
    if in_plugin(path):
        return "file"
    raw = [p for p in path.replace("\\", "/").split("/") if p]
    parts = [canonical(p) for p in raw]
    for kind, patterns in (("file", _FILES), ("folder", _FOLDERS)):
        for pattern in patterns:
            if not _ends_in(parts, pattern):
                continue
            at = len(parts) - len(pattern)
            before = "/".join(raw[:at])
            prefix = f"/{before}" if path.startswith("/") else before or "."
            if parts[at] == FOLDER or os.path.isdir(os.path.join(prefix, FOLDER)):
                return kind
    return None


@functools.lru_cache(maxsize=4096)
def _real(path: str) -> str:
    try:
        return os.path.realpath(path)
    except (OSError, ValueError):
        return path


@dataclasses.dataclass(frozen=True)
class Place:
    """Where a command runs: the hook's folder and the home folder, and `here`, the `cd` made on the line."""

    cwd: str
    home: str
    #: None once the line changes to a folder that text cannot tell.
    here: str | None = ""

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
            joined = os.path.normpath(os.path.join(self.folder, spelling))
            found += [joined, _real(joined)]
        return found

    def moved(self, word: str) -> Place:
        """This place after `cd word`."""
        target = self.expand(word) if word else self.home
        if self.here is None or "$" in target or "`" in target or target == "-":
            return dataclasses.replace(self, here=None)
        return dataclasses.replace(self, here=os.path.join(self.here, target))

    def kind(self, word: str) -> str | None:
        """What protected thing a word names from here: "file", "folder" or None."""
        kinds = {protected(path) for path in self.paths(word)}
        return "file" if "file" in kinds else "folder" if "folder" in kinds else None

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
            if any(a.startswith(base) or _real(a).startswith(base) for a in anchors):
                return True
        return False
