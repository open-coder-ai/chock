"""Which shell commands and writes would change a guardrails toggle file or accept custom code (stdlib only).

Paths are folded as protect-agent-config folds them: backslashes read as slashes, `//`, `/./` and `..` folded, case
ignored, links followed. The shell side is best effort. Its floor: any word naming a file called guardrails.json, or
the `.chock` folder in a command that can move a folder into place, counts, and only commands that read are let
through. `more` and `switch` add refusals; `reads` holds the narrow exceptions; git is never run.
"""

from __future__ import annotations

import functools
import itertools
import re
from collections.abc import Callable
from pathlib import Path

from . import more, switch
from .messages import INSTALL_REFUSED, LOG_REFUSED, REFUSED, TOO_LONG
from .names import assembled, base_is, fold, names_file, real_path
from .reads import (
    GIT_READERS,
    READERS,
    copies_out,
    glob_misses_folder,
    is_read,
    only_reads,
    same_name_elsewhere,
    without_prose,
)
from .shell import (
    ASSIGNMENT,
    EXE,
    command_of,
    joined,
    quoted_lines,
    segments,
    split_redirects,
    unwrapped,
    without_heredocs,
)
from .where import FOLDER, MENTION, Place, canonical, in_plugin, in_state, settings_folder

NAME = "guardrails.json"
#: The sha256 `chock bundle` records of the file it wrote, under `.chock/state/`: protected as the file is.
RECORD = "guardrails.sha256"
SESSION = "guardrails-session-"  # a session's binding to the toggle files it saw, in `.chock/state/`
NAMES = (NAME, RECORD, SESSION)
SAMPLES = (NAME, RECORD, f"{SESSION}x.json")
TOGGLE = f"{FOLDER}/{NAME}"
PROTECTED = (TOGGLE, f"{FOLDER}/state/{RECORD}")
#: The decision log's settings, one per scope: how much chock logs is a person's call, raised or lowered.
LOG_SETTINGS = "chock-log.json"
#: The install marker inside every chock-built plugin: it records the custom-policy hashes a person accepted.
MARKER = "chock.selection.json"
#: `chock install --trust-local <id>=<sha256>` accepts custom code without asking: only a person passes it.
TRUST_FLAG = "--trust"
#: Past these a line is refused unread, so that no line can outlast the hook's time.
MAX_CHARS, MAX_SEGMENTS = 50_000, 2_000

#: Commands that run other text: with the toggle file named anywhere in the line, they could reach it unseen.
EXECUTORS = frozenset(
    {
        "sh", "bash", "zsh", "dash", "ksh", "fish", "eval", "source", ".", "xargs", "parallel", "env", "sudo",
        "doas", "nohup", "timeout", "nice", "exec", "command", "builtin", "python", "python3", "py", "node",
        "perl", "ruby", "php", "pwsh", "powershell", "cmd", "find", "awk", "sed", "invoke-expression", "iex",
    }
)  # fmt: skip
#: Commands that can put a folder in place of `.chock`, with a toggle file inside it.
FOLDER_WRITERS = frozenset({"mv", "cp", "ln", "rsync", "install", "tar", "unzip", "ditto", "move-item", "copy-item"})
#: `chock` as a runner or installer spells it: bare, or with a version, extra or source after it.
_CHOCK = re.compile(r"chock(?:[@=<>~!\[\s].*)?$")
_CHOCK_MODULE = re.compile(r"-[a-z]*mchock(?:\..*)?$")


@functools.lru_cache(maxsize=8192)
def names_toggle(token: str, cwd: Path) -> bool:
    """Whether a shell word can name a toggle file or its record: as written, folded, or through a link."""
    texts = (fold(token), real_path(token, cwd))
    return any(n in t for t in texts for n in NAMES) or any(base_is(t, s) for t in texts for s in SAMPLES)


def names_folder(token: str, cwd: Path) -> bool:
    """Whether a shell word names the `.chock` folder itself."""
    return base_is(fold(token), FOLDER) or base_is(real_path(token, cwd), FOLDER)


@functools.lru_cache(maxsize=8192)
def names_marker(token: str, cwd: Path) -> bool:
    """Whether a shell word can name an install marker: as written, folded, or through a link."""
    return MARKER in fold(token) or names_file(token, cwd, MARKER)


@functools.lru_cache(maxsize=8192)
def names_log(token: str, cwd: Path) -> bool:
    """Whether a shell word can name a log settings file: as written, folded, or through a link."""
    return LOG_SETTINGS in fold(token) or names_file(token, cwd, LOG_SETTINGS, folder=FOLDER)


def is_log_path(path: str, root: Path) -> bool:
    """Whether a written path is a log settings file (in any `.chock` folder), as written or through links."""
    return any(("/" + folded).endswith(f"/{FOLDER}/{LOG_SETTINGS}") for folded in (fold(path), real_path(path, root)))


def is_marker_path(path: str, root: Path) -> bool:
    """Whether a written path is an install marker, as written or through links."""
    return any(base_is(folded, MARKER) for folded in (fold(path), real_path(path, root)))


def is_toggle_path(path: str, root: Path) -> bool:
    """Whether a written path is a toggle file, its record, a folder holding them or a file of the plugin."""
    forms = (fold(path), real_path(path, root), real_path(path, Path.cwd()))
    spellings = ["/".join(canonical(p) for p in form.split("/")) for form in forms]
    if any(s == want or s.endswith("/" + want) for s in spellings for want in PROTECTED):
        return True
    if any(in_state(s) and (s.endswith(".seen") or f"/{SESSION}" in s) for s in spellings):
        return True  # other files under a state folder stay writable by the file tool
    return any(in_plugin(s) or settings_folder(s) for s in spellings)


def _bundle_switch(name: str, args: list[str]) -> bool:
    """`chock ... bundle on|off` or `bundle status --adopt`: the toggle file's writers, which only a person runs."""
    words = [name, *(a.lower() for a in args)]
    if not _runs_chock(words):
        return False
    if "bundle" in words and any(w.startswith("--adopt") for w in words):
        return True
    return any(w == "bundle" and nxt in ("on", "off") for w, nxt in itertools.pairwise(words))


def _runs_chock(words: list[str]) -> bool:
    """Whether lower-cased words run chock: itself, a runner's spelling of it, or `python -m chock[.<module>]`."""
    if any(_CHOCK.match(w.rsplit("/", 1)[-1].removesuffix(EXE)) or _CHOCK_MODULE.match(w) for w in words):
        return True
    return any(flag.endswith("m") and w.startswith("chock.") for flag, w in itertools.pairwise(words))


def _names_chock(words: tuple[str, ...]) -> bool:
    """Whether a segment runs chock: `chock`, a path ending in it, or `python -m chock[.<module>]`."""
    lowered = [w.replace("\\", "/").lower().removesuffix(EXE) for w in words]
    return any(w == "chock" or w.endswith("/chock") or w.startswith("chock.") for w in lowered)


def _trusts_local(words: tuple[str, ...]) -> bool:
    """`chock ... --trust-local`, in any spelling argparse could read, with or without `=`."""
    runs = _names_chock(words) or _runs_chock([w.replace("\\", "/").lower() for w in words])
    return runs and any(w.split("=", 1)[0].lower().startswith(TRUST_FLAG) for w in words)


def _writes(words: tuple[str, ...], cwd: Path, names: Callable[[str, Path], bool]) -> bool:
    """Whether a segment could write a file `names(token, cwd)` matches; readers and git readers pass."""
    name, args = command_of(words)
    plain, targets = split_redirects(words)
    if any(names(t, cwd) for t in targets) or any(
        ASSIGNMENT.match(t) and names(t.split("=", 1)[1], cwd) for t in plain
    ):
        return True
    if not any(names(t, cwd) for t in plain) or name in READERS or is_read(words):
        return False
    sub = next((a.lower() for a in args if not a.startswith("-")), "")
    return not (name == "git" and sub in GIT_READERS)


def _acts_elsewhere(words: tuple[str, ...]) -> bool:
    """Whether a segment may act beyond the words it names: a searching `find`, or anything naming `.chock`."""
    return (unwrapped(words)[0] == "find" and not is_read(words)) or any(MENTION.search(w) for w in words)


def _toggle_word(token: str, cwd: Path, *, words: tuple[str, ...], place: Place) -> bool:
    """`names_toggle`, less a same-named file elsewhere or a glob that cannot reach one."""
    if not names_toggle(token, cwd):
        return False
    return _acts_elsewhere(words) or not same_name_elsewhere(token, unwrapped(words)[0], place)


def _segment_refused(words: tuple[str, ...], cwd: Path, place: Place) -> bool:
    name, args = command_of(words)
    if copies_out(words, place):
        return any(names_toggle(t, cwd) for t in split_redirects(words)[1])
    command = unwrapped(words)[0]
    folders = [a for a in args if name in FOLDER_WRITERS and names_folder(a, cwd)]
    if any(not glob_misses_folder(a, command, place) for a in folders):
        return True
    return _writes(words, cwd, functools.partial(_toggle_word, words=words, place=place))


#: Text that a name fragment held in a variable or an escape could complete into a protected path.
_EXPANDED = re.compile(r"\$|`")
#: Fragments a protected name can be assembled from; a write that expands a variable next to one is refused.
_FRAGMENTS = ("guard", "rails", "sha256")


def _expanded_write(words: tuple[str, ...], lowered: str) -> bool:
    """Whether a segment writes through a path word built by expansion, on a line that mentions a protected fragment."""
    name, _ = command_of(words)
    plain, targets = split_redirects(words)
    written = targets + ([] if name in READERS or is_read(words) else plain)
    if not any(_EXPANDED.search(word) for word in written):
        return False
    return any(fragment in lowered for fragment in _FRAGMENTS)


def _hidden(command: str, lines: tuple[tuple[str, ...], ...], wanted: list[str]) -> bool:
    """Whether a line that names every `wanted` text also runs other text it could hide them in."""
    lowered = fold(command)
    if not all(w in lowered for w in wanted):
        return False
    return "$(" in command or "`" in command or any(command_of(s)[0] in EXECUTORS for s in lines)


def install_refused(command: str, cwd: Path) -> bool:
    """Whether an agent's command could accept custom code: `--trust-local`, or a write to an install marker."""
    lines = segments(command)
    if any(_trusts_local(s) or _writes(s, cwd, names_marker) for s in lines):
        return True
    if TRUST_FLAG in fold(command) and any(_names_chock(s) for s in lines):
        return True  # the flag set in a variable or built elsewhere on the line that runs chock
    return _hidden(command, lines, ["chock", TRUST_FLAG]) or _hidden(command, lines, [MARKER])


def _floor(command: str, place: Place) -> bool:
    """The floor, for one reading of the line: a write to a named file, or a named file next to run text."""
    lines = tuple(without_prose(words) for words in segments(command))
    lowered = fold(command)
    cwd = Path(place.cwd)
    blanked = {w for words in segments(command) for w in words} - {w for words in lines for w in words}
    named = False
    for words in lines:
        here = place.within(words)
        if _segment_refused(words, cwd, here) or _expanded_write(words, lowered):
            return True
        if any(_toggle_word(w, cwd, words=words, place=here) for w in words):
            named = True
        if not _acts_elsewhere(words):
            blanked.update(w for w in words if names_toggle(w, cwd) and same_name_elsewhere(w, "rm", here))
        if any(_line_refused(line, here) for line in quoted_lines(words)):
            return True
        place = place.after(words)
    for word in sorted(blanked, key=len, reverse=True):
        lowered = lowered.replace(fold(word), " ") if word else lowered
    if not (named or any(name in lowered for name in NAMES)):
        return False
    return "$(" in command or "`" in command or any(command_of(s)[0] in EXECUTORS and not is_read(s) for s in lines)


def _line_refused(command: str, place: Place) -> bool:
    """Every rule, for one reading of a line run at `place`."""
    if any(_bundle_switch(*command_of(without_prose(words))) for words in segments(command)):
        return True
    if switch.refused(command) or more.refused(command, place):
        return True
    return not only_reads(command) and _floor(command, place)


def _too_long(command: str) -> bool:
    return len(command) > MAX_CHARS or len(segments(command)) > MAX_SEGMENTS


def refuses(command: str, cwd: Path) -> bool:
    """Whether an agent's shell command could write a toggle file, delete the state or switch a member.

    Text only: a name built by code (`chr`, base64, `reverse`, `replace`), read from a file or the environment,
    or written into a script that runs later is not seen.
    """
    text = joined(without_heredocs(command))
    slashed = text.replace("\\", "/")
    place = Place.at(cwd)
    if _line_refused(text, place) or _line_refused(assembled(text), place):
        return True
    return slashed != text and any(more.refused(view, place) for view in (slashed, assembled(slashed)))


def log_refused(command: str, cwd: Path) -> bool:
    """Whether an agent's shell command could write a log settings file."""
    place = Place.at(cwd)
    lines = segments(command)
    for words in lines:
        here = place.within(words)
        if _writes(words, Path(here.folder) if here.here is not None else cwd / FOLDER, names_log):
            return True
        place = place.after(words)
    return _hidden(command, lines, [LOG_SETTINGS])


def refusal(command: str, cwd: Path) -> str | None:
    """The refusal an agent's shell command gets, or None when it may run."""
    text = without_heredocs(command)
    if _too_long(text):
        return REFUSED + TOO_LONG
    if refuses(command, cwd):
        return REFUSED
    if log_refused(text, cwd):
        return LOG_REFUSED
    return INSTALL_REFUSED if install_refused(text, cwd) else None
