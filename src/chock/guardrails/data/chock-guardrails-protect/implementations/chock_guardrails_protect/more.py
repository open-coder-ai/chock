"""Refusals added to the floor: each a small test over the same line, none of them ever allows one (stdlib only)."""

from __future__ import annotations

import fnmatch
import os
import re
import sys
from pathlib import Path

from . import gitclean, switch
from .helper import adds_only
from .names import braces, fold, glob_is, real_path
from .simple import NOT_SIMPLE, filters
from .words import (
    ASSIGNMENT,
    FOLDER,
    GLOB,
    PLUGIN,
    UNRESOLVED,
    anchors,
    basename,
    expanded,
    holds,
    in_plugin,
    lex,
    mentions,
    place,
    program,
    segments,
    spells_parent,
    views,
)

#: Programs that write nothing but what a redirection says.
HARMLESS = frozenset(
    {
        "", "cat", "less", "more", "head", "tail", "grep", "egrep", "fgrep", "rg", "ag", "wc", "ls", "dir", "stat",
        "file", "diff", "cmp", "jq", "md5sum", "sha1sum", "sha256sum", "shasum", "b2sum", "echo", "printf", "test",
        "[", "[[", "realpath", "readlink", "basename", "dirname", "od", "xxd", "hexdump", "strings", "bat", "du",
        "tree", "find", "sed", "cd", "pushd", "popd", "mkdir", "true", "false", ":", "for", "done", "fi", "chock",
        "get-content", "gc", "type", "select-string", "get-item", "get-childitem", "test-path",
    }
)  # fmt: skip
_GIT_HARMLESS = frozenset(
    {"status", "diff", "log", "show", "blame", "grep", "ls-files", "ls-tree", "cat-file", "check-ignore", "add",
     "commit", "rev-parse", "fetch"}
)  # fmt: skip
_WRITING = re.compile(r"--out|-o$|-r$|-delete|-exec|-ok|-fprint|-fls|--in-place|-[a-z]*i")
_DELETERS = frozenset(
    {"rm", "rmdir", "rd", "del", "erase", "remove-item", "ri", "trash", "trash-put", "mv", "move-item", "rsync",
     "robocopy"}
)  # fmt: skip
_RECURSIVE = re.compile(r"-(?!force$)[a-qs-z]*r[a-z]*$|--recursive|--delete|--remove|/s$|/mir$|/purge$", re.IGNORECASE)
_LISTERS = frozenset({"ls", "dir", "gci", "get-childitem", "find", "for"})
_HIDDEN = re.compile(r"-[1hilrst]*a[1ahilrst]*|--all|--almost-all|-force|(?:.*/)?\.\*", re.IGNORECASE)
_FILTERS = frozenset({"-name", "-iname", "-path", "-ipath", "-regex", "-empty"})
#: A `find` filter that can reach what a settings folder holds, a session's note among it.
_HELD = re.compile(r"\.chock|guardrails|\.seen|state")
_NOTE = "guardrails-session-on-x.seen"
#: `git -c` settings whose value is a command git runs.
_RUNS = re.compile(r"(?:alias\.|core\.(?:pager|editor|sshcommand)=|diff\.external=)", re.IGNORECASE)
#: Options of a shell that change what a glob reaches.
_OPTIONS = frozenset({"shopt", "set", "setopt", "unsetopt"})
#: After one of these the text cannot tell which folder the next command runs in.
_ELSEWHERE = frozenset({"popd", "eval", "source", "."})
#: Folders one line is followed into; past them it is unknown.
_MOST_FOLDERS = 8
_DEPTH = 2


def _speech(words: list[str]) -> set[int]:
    """Where a commit's, tag's or `gh` message stands, unless the shell would run something inside it."""
    git = gitclean.call(words)
    committing = git is not None and git[0] in ("commit", "tag")
    if committing:
        flags = ("-m", "--message")
    elif program(words)[0] == "gh":
        flags = ("--title", "--body")
    else:
        return set()
    found = set()
    for i, word in enumerate(words):
        at, value = i, ""
        if word in flags or (committing and re.fullmatch(r"-[a-zA-Z]*m", word)):
            at, value = i + 1, "".join(words[i + 1 : i + 2])
        elif word.partition("=")[0] in flags:
            value = word.partition("=")[2]
        elif committing and word.startswith("-m"):
            value = word[2:]
        if value and "$(" not in value and "`" not in value:
            found.add(at)
    return found


def _without_speech(found: list[tuple[list[str], list[str]]]) -> list[tuple[list[str], list[str]]]:
    """The segments the additions judge: message texts dropped, on a line of `git` and `gh` alone."""
    if any(program(w)[0] not in ("git", "gh") or any("alias." in a for a in w) for w, _ in found):
        return found
    return [([w for i, w in enumerate(words) if i not in _speech(words)], targets) for words, targets in found]


def _run_text(found: list[tuple[list[str], list[str]]]) -> list[str]:
    """Texts the line hands to a shell to run: `-c` and the like, and an alias made with `!`."""
    texts = []
    for words, _ in found:
        name, args = program(words)
        if name == "gh" and args[:2] == ["alias", "set"]:
            texts += args[3:]
        elif any(basename(w) in switch.SHELLS for w in words):
            texts += [w for w in args if any(c.isspace() for c in w)]
        else:
            texts += [w.partition("=")[2] for w in words if _RUNS.match(w)]
    return [t.lstrip("!") for t in texts]


def _git_reads(words: list[str]) -> bool:
    git = gitclean.call(words)
    if any("alias." in w for w in words) or git[0] not in _GIT_HARMLESS:
        return False
    return not any(a.startswith(("--out", "--up")) for a in git[1])


def _harmless(words: list[str], targets: list[str], cwd: Path, text: str) -> bool:
    """Whether a segment of a line that names a protected thing only reads."""
    name, args = program(words)
    written = any(UNRESOLVED.search(t) or GLOB.search(t) or mentions(t, cwd) for t in targets)
    assigned = [m[2] for m in map(ASSIGNMENT.match, words[: len(words) - len(args)]) if m]
    substituted = any(("$(" in w or "`" in w) and f"'{w}'" not in text and mentions(w, cwd) for w in args)
    if written or substituted or any(mentions(v, cwd) for v in assigned):
        return False
    if name == "git":
        return _git_reads(words)
    if name in ("sed", "find", "tree", "xxd"):
        if name == "sed":
            script = next((a for a in args if not a.startswith("-")), "")
            return "-n" in args and not _WRITING.match(" ".join(args)) and not re.search(r"[wie]", script)
        return not any(_WRITING.match(a) for a in args if a.startswith("-") and not (name == "find" and a == "-iname"))
    return name in HARMLESS or filters(name, args)


def _targets(name: str, args: list[str]) -> list[str]:
    plain = [a for a in args if not a.startswith("-") and not (len(a) == 2 and a[0] == "/")]  # noqa: PLR2004
    if name in ("mv", "move-item") and len(plain) > 1 and not any(a.startswith(("-t", "--target")) for a in args):
        return plain[:-1]
    return plain


def _finds(args: list[str], cwd: Path, bases: list[Path], *, fed: bool) -> bool:
    """A `find` that deletes, or runs a command on, what is protected or what holds it."""
    values = [args[i + 1].lower() for i, a in enumerate(args[:-1]) if a in _FILTERS]
    held = any(_HELD.search(v) or glob_is(v, FOLDER) or glob_is(v, _NOTE) for v in values)
    runs = any(a.startswith(("-exec", "-ok")) for a in args)
    deletes = "-delete" in args or any(basename(a) in _DELETERS for a in args)
    first = next((i for i, a in enumerate(args) if a.startswith("-")), len(args))
    starts = [place(a, b) for a in args[:first] for b in bases]
    if PLUGIN and (deletes or runs) and any(PLUGIN.startswith(s.rstrip("/") + "/") for s in starts):
        return True
    acts = deletes or (held and (fed or runs))
    return acts and (held or not _FILTERS & set(args)) and any(holds(s, cwd) for s in starts)


def _removes_parent(words: list[str], cwd: Path, bases: list[Path], marks: set[str]) -> bool:
    """A recursive delete, move or mirror of a folder that holds a settings folder or the plugin."""
    start = next((i for i, w in enumerate(words) if basename(w) in _DELETERS or basename(w) == "find"), None)
    if start is None:
        return False
    name, args = basename(words[start]), words[start + 1 :]
    if name == "find":
        return _finds(args, cwd, bases, fed="fed" in marks)
    listed = (braces(t) if "{" in t else t.split(",") for t in _targets(name, args))  # or a PowerShell list
    targets = [p for spelt in listed for p in spelt if p]
    # a bracket glob can spell any name, so none is allowed where a settings folder is in reach
    spelled = any("[" in t for t in targets) and any(map(anchors, bases))
    if not spelled and name not in ("mv", "move-item") and not any(_RECURSIVE.match(a) for a in args):
        return False
    if spelled or ("lost" in marks and any(not t.startswith(("/", "~")) for t in targets)):
        return True
    literal = [t for t in targets if t != "{}" and not t.startswith("$")]
    inside = "fed" in marks and any(FOLDER in b.parts for b in bases)  # a listing of `.chock` piped on
    if not literal and (inside or ("hidden" in marks and holds(str(cwd), cwd))):
        return True
    every = "options" in marks
    return any(_reaches(place(t, b), cwd, every=every) for t in targets for b in bases)


def _reaches(path: str, cwd: Path, *, every: bool) -> bool:
    """Whether a path, or a glob that takes hidden names, takes in a folder that holds what is protected."""
    last = os.path.basename(path)
    if GLOB.search(path) and PLUGIN and spells_parent(path, every=every):
        return True
    if GLOB.search(last):
        hidden = every or last.startswith(".")
        return hidden and fnmatch.fnmatchcase(FOLDER, last) and holds(os.path.dirname(path), cwd)
    return not UNRESOLVED.search(path) and holds(path, cwd)


def _folders(found: list[tuple[list[str], list[str]]], cwd: Path) -> tuple[list[str], bool, bool]:
    """(folders the line's commands may run in, whether one cannot be told, whether there are too many to follow)."""
    current = str(cwd)
    visited, unresolved = {current: None}, False
    for words, _ in found:
        name, args = program(words)
        if name in _ELSEWHERE:
            unresolved = True
        if name not in ("cd", "pushd"):
            continue
        target = next((a for a in args if a == "-" or not a.startswith("-")), "~")
        if target == "-" or UNRESOLVED.search(target):
            unresolved = True
            continue
        current = place(target, Path(current))
        visited[current] = None
        if len(visited) > _MOST_FOLDERS:
            return list(visited), True, True
    return list(visited), unresolved, False


def _marks(found: list[tuple[list[str], list[str]]], text: str) -> set[str]:
    """What the line says about how a delete on it is fed and what its globs take."""
    programs = [(program(words)[0], words) for words, _ in found]
    marks = set()
    if "dotglob" in text or any(n in _LISTERS and any(map(_HIDDEN.fullmatch, w)) for n, w in programs):
        marks.add("hidden")
    if "GLOBIGNORE" in text or any(n in _OPTIONS for n, _ in programs):
        marks.add("options")
    if any(basename(w) in ("xargs", "read") for _, words in programs for w in words):
        marks.add("fed")
    return marks


def _refused_view(command: str, text: str, cwd: Path, depth: int = 0) -> bool:
    found = segments(lex(switch.reworded(text)))
    words = expanded([w for s in found for w in s[0]], len(command))
    flat = iter(words)
    found = _without_speech([([next(flat) for _ in s[0]], s[1]) for s in found])
    heredoc = any(w.startswith("<<") for s, _ in found for w in s)
    if (heredoc and "guardrails" in text.lower()) or switch.switches(found, text):
        return True
    bases, unresolved, lost = _folders(found, cwd)
    marks = _marks(found, text) | ({"lost"} if lost else set())
    unknown = unresolved or any(w.startswith("GIT_") and "=" in w for w in words)
    simple = not NOT_SIMPLE.search(command)
    folders = [Path(b) for b in bases]
    stale, said = False, {}
    for segment, targets in found:
        cleans = gitclean.removes(segment, bases, unknown=unknown, simple=simple, stale=stale)
        if cleans or _removes_parent(segment, cwd, folders, marks):
            return True
        stale = stale or gitclean.stales(segment)
        name = program(segment)[0]
        # a session's note, written after a change to a folder the text cannot tell
        if unresolved and name not in HARMLESS and any(w.lower().endswith(".seen") for w in [*segment, *targets]):
            return True
        if name != "mkdir":  # a folder made puts no file at a protected place
            said.update(dict.fromkeys([*gitclean.without_excludes(segment), *targets]))
    named = any(mentions(w, b) for w in said for b in folders)
    if named and not all(_harmless(segment, targets, cwd, text) for segment, targets in found):
        return True
    return depth < _DEPTH and any(_refused_view(command, inner, cwd, depth + 1) for inner in _run_text(found))


def _roots() -> list[str]:
    """The plugin's folder: as resolved, and as the hook spelled it when it ran this guard."""
    script = Path(os.path.abspath(sys.argv[0])).parents
    spelled = script[3].as_posix() if len(script) > 3 else ""  # noqa: PLR2004
    return [PLUGIN, spelled if spelled and os.path.realpath(spelled) == os.path.realpath(PLUGIN) else ""]


def refused(command: str, cwd: Path) -> bool:
    """Whether a line deletes, moves or writes what the floor does not see, or switches a member."""
    if PLUGIN and adds_only(command, _roots(), sys.executable):
        return False
    return any(_refused_view(command, text, cwd) for text in views(command))


def is_protected_path(path: str, root: Path) -> bool:
    """A written path that is a settings folder, a Windows alias of a settings file, a note, or the plugin's own."""
    for base in (root, Path.cwd()):
        for form in (fold(path), real_path(path, base)):
            parts = [_canonical(p) for p in real_path(form, base).split("/")]
            if in_plugin("/".join(parts)) or parts[-1] == FOLDER or parts[-2:] == [FOLDER, "state"]:
                return True
            if parts[-2:] == [FOLDER, "guardrails.json"] or parts[-3:] == [FOLDER, "state", "guardrails.sha256"]:
                return True
            in_state = parts[-3:-1] == [FOLDER, "state"]
            if in_state and (parts[-1].startswith("guardrails-session-") or parts[-1].endswith(".seen")):
                return True
    return False


def _canonical(part: str) -> str:
    """A path part as Windows would open it: no stream name, no trailing dot or space."""
    if part in ("", ".", ".."):
        return part
    if re.fullmatch(r"chock~\d", part):
        return FOLDER
    if len(part) > 2:  # noqa: PLR2004 -- a drive such as `c:` keeps its colon
        part = part.split(":", 1)[0]
    return part.rstrip(". ") or part
