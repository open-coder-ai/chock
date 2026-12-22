"""Which shell commands and writes would change a guardrails toggle file or accept custom code (stdlib only).

Paths are folded as protect-agent-config folds them: backslashes read as slashes, `//`, `/./` and `..` folded, case
ignored, links followed. The shell side is best effort: what a command writes or deletes is read from its words
(`toggle`), and git is never run.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .names import base_is, fold, names_file, real_path
from .shell import ASSIGNMENT, EXE, READERS, command_of, segments, split_redirects
from .targets import FOLDER, SESSION, canonical, protected
from .toggle import refuses

#: The decision log's settings, one per scope: how much chock logs is a person's call, raised or lowered.
LOG_SETTINGS = "chock-log.json"
#: The install marker inside every chock-built plugin: it records the custom-policy hashes a person accepted.
MARKER = "chock.selection.json"
#: `chock install --trust-local <id>=<sha256>` accepts custom code without asking: only a person passes it.
TRUST_FLAG = "--trust"

REFUSED = (
    "chock: an agent may not change .chock/guardrails.json or ~/.chock/guardrails.json (or their .chock/state "
    "record or session binding), the files that switch "
    "this bundle's guardrails on and off, nor delete or move a `.chock` or `.chock/state` folder, nor run "
    "`chock bundle on|off` or `--adopt`, nor change or run anything in this plugin's own installed folder. "
    "Reading is fine. To clean or stash untracked files, leave the folder "
    "out (`git clean -fd -e .chock`) or name the paths you mean. To switch a policy, show the person "
    "the exact `chock bundle on|off <policy-id>` command to run in their own shell, and wait."
)

INSTALL_REFUSED = (
    "chock: an agent may not accept custom policy code for a person: no `chock install --trust-local` and no write "
    "to an install marker (chock.selection.json). Reading is fine. Show the person the exact "
    "`chock install --selection <file> --trust-local <id>=<sha256>` command to run in their own shell after they "
    "read the code, or let them run `chock install` in a terminal and answer its question; then wait."
)

LOG_REFUSED = (
    "chock: an agent may not change .chock/chock-log.json or ~/.chock/chock-log.json, the files that set how much "
    "chock logs (level, max_bytes), whether to raise or lower it. Reading is fine. Show the person the exact JSON "
    "to put in the file from their own editor or shell, and wait."
)

#: git subcommands that leave the working tree's files as they are.
GIT_READERS = frozenset({"status", "diff", "log", "show", "blame", "grep", "ls-files", "add", "commit", "rev-parse"})
#: Commands that run other text: with a marker or a log setting named in the line, they could reach it unseen.
EXECUTORS = frozenset(
    {
        "sh", "bash", "zsh", "dash", "ksh", "fish", "eval", "source", ".", "xargs", "parallel", "env", "sudo",
        "doas", "nohup", "timeout", "nice", "exec", "command", "builtin", "python", "python3", "py", "node",
        "perl", "ruby", "php", "pwsh", "powershell", "cmd", "find", "awk", "sed", "invoke-expression", "iex",
    }
)  # fmt: skip


def names_marker(token: str, cwd: Path) -> bool:
    """Whether a shell word can name an install marker: as written, folded, or through a link."""
    return MARKER in fold(token) or names_file(token, cwd, MARKER)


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
    """Whether a written path is a toggle file, its record or a folder holding them, as written or through links."""
    spellings = ["/".join(canonical(p) for p in form.split("/")) for form in (fold(path), real_path(path, root))]
    return any(protected(s) or f"/{FOLDER}/state/{SESSION}" in "/" + s for s in spellings)


def _runs_chock(words: tuple[str, ...]) -> bool:
    """Whether a segment runs chock: `chock`, a path ending in it, or `python -m chock[.<module>]`."""
    lowered = [w.replace("\\", "/").lower().removesuffix(EXE) for w in words]
    return any(w == "chock" or w.endswith("/chock") or w.startswith("chock.") for w in lowered)


def _trusts_local(words: tuple[str, ...]) -> bool:
    """`chock ... --trust-local`, in any spelling argparse could read, with or without `=`."""
    return _runs_chock(words) and any(w.split("=", 1)[0].lower().startswith(TRUST_FLAG) for w in words)


def _writes(words: tuple[str, ...], cwd: Path, names: Callable[[str, Path], bool]) -> bool:
    """Whether a segment could write a file `names(token, cwd)` matches; readers and git readers pass."""
    name, args = command_of(words)
    plain, redirected = split_redirects(words)
    if any(names(t, cwd) for t in redirected) or any(
        ASSIGNMENT.match(t) and names(t.split("=", 1)[1], cwd) for t in plain
    ):
        return True
    if not any(names(t, cwd) for t in plain) or name in READERS:
        return False
    sub = next((a.lower() for a in args if not a.startswith("-")), "")
    return not (name == "git" and sub in GIT_READERS)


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
    if TRUST_FLAG in fold(command) and any(_runs_chock(s) for s in lines):
        return True  # the flag set in a variable or built elsewhere on the line that runs chock
    return _hidden(command, lines, ["chock", TRUST_FLAG]) or _hidden(command, lines, [MARKER])


def log_refused(command: str, cwd: Path) -> bool:
    """Whether an agent's shell command could write a log settings file."""
    lines = segments(command)
    return any(_writes(s, cwd, names_log) for s in lines) or _hidden(command, lines, [LOG_SETTINGS])


def refusal(command: str, cwd: Path) -> str | None:
    """The refusal an agent's shell command gets, or None when it may run."""
    if refuses(command, cwd):
        return REFUSED
    if log_refused(command, cwd):
        return LOG_REFUSED
    return INSTALL_REFUSED if install_refused(command, cwd) else None
