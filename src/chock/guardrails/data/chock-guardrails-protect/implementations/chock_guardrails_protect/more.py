"""Refusals added to the floor: each a small test over the same line, none of them ever allows one (stdlib only)."""

from __future__ import annotations

import fnmatch
import os
import re
import sys
from pathlib import Path

from . import gitclean, switch
from .helper import adds_only
from .names import fold, glob_is, real_path
from .simple import NOT_SIMPLE, filters
from .words import (
    ASSIGNMENT,
    FOLDER,
    GLOB,
    PLUGIN,
    UNRESOLVED,
    basename,
    expanded,
    holds,
    in_plugin,
    lex,
    mentions,
    place,
    program,
    segments,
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
_FILTERS = frozenset({"-name", "-iname", "-path", "-ipath", "-regex", "-empty", "-newer"})
#: A `find` filter that can reach what a settings folder holds, a session's note among it.
_HELD = re.compile(r"\.chock|guardrails|\.seen|state")
_NOTE = "guardrails-session-on-x.seen"
#: Options of a shell that change what a glob reaches.
_OPTIONS = frozenset({"shopt", "set", "setopt", "unsetopt"})
#: After one of these the text cannot tell which folder the next command runs in.
_ELSEWHERE = frozenset({"popd", "eval", "source", "."})


def _speech(words: list[str], text: str) -> set[int]:
    """Where a commit's, tag's or `gh` message stands: prose, unless the shell would run something inside it."""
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
        runs = "$(" in value or "`" in value
        if value and (not runs or f"'{value}'" in text):
            found.add(at)
    return found


def _without_speech(found: list[tuple[list[str], list[str]]], text: str) -> list[tuple[list[str], list[str]]]:
    """The segments the additions judge: message texts dropped, unless a pipe may carry them into a shell."""
    names = [basename(w) for words, _ in found for w in words]
    if "|" in text and any(n in switch.SHELLS or switch.INTERPRETERS.fullmatch(n) for n in names):
        return found
    kept = []
    for words, targets in found:
        prose = _speech(words, text)
        kept.append(([w for i, w in enumerate(words) if i not in prose], targets))
    return kept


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


def _finds_held(args: list[str]) -> bool:
    """Whether a `find` filter can pick a settings folder or what it holds."""
    values = [args[i + 1].lower() for i, a in enumerate(args[:-1]) if a in _FILTERS]
    return any(_HELD.search(v) or glob_is(v, FOLDER) or glob_is(v, _NOTE) for v in values)


def _removes_parent(words: list[str], cwd: Path, bases: list[Path], marks: set[str]) -> bool:
    """A recursive delete, move or mirror of a folder that holds a settings folder or the plugin."""
    start = next((i for i, w in enumerate(words) if basename(w) in _DELETERS or basename(w) == "find"), None)
    if start is None:
        return False
    name, args = basename(words[start]), words[start + 1 :]
    if name == "find":
        held = _finds_held(args)
        acts = "-delete" in args or any(basename(a) in _DELETERS for a in args)
        acts = acts or (held and ("fed" in marks or any(a.startswith(("-exec", "-ok")) for a in args)))
        first = next((i for i, a in enumerate(args) if a.startswith("-")), len(args))
        reached = held or not _FILTERS & set(args)
        return acts and reached and any(holds(place(a, b), cwd) for a in args[:first] for b in bases)
    if name not in ("mv", "move-item") and not any(_RECURSIVE.match(a) for a in args):
        return False
    targets = _targets(name, args)
    literal = [t for t in targets if t != "{}" and not t.startswith("$")]
    if not literal and "hidden" in marks and holds(str(cwd), cwd):
        return True
    every = "options" in marks
    return any(_reaches(place(target, base), cwd, every=every) for target in targets for base in bases)


def _reaches(path: str, cwd: Path, *, every: bool) -> bool:
    """Whether a path, or a glob that takes hidden names, takes in a folder that holds what is protected."""
    last = os.path.basename(path)
    if GLOB.search(last):
        hidden = every or last.startswith(".")
        return hidden and fnmatch.fnmatchcase(FOLDER, last) and holds(os.path.dirname(path), cwd)
    return not UNRESOLVED.search(path) and holds(path, cwd)


def _folders(found: list[tuple[list[str], list[str]]]) -> list[str]:
    """What the line changes folder to; `-` where the text cannot tell."""
    changed = []
    for words, _ in found:
        name, args = program(words)
        if name in ("cd", "pushd"):
            changed += [a for a in args if a == "-" or not a.startswith("-")] or ["~"]
        elif name in _ELSEWHERE:
            changed.append("-")
    return changed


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


def _refused_view(command: str, text: str, cwd: Path) -> bool:
    found = segments(lex(switch.reworded(text)))
    words = expanded([w for s in found for w in s[0]], len(command))
    flat = iter(words)
    found = _without_speech([([next(flat) for _ in s[0]], s[1]) for s in found], text)
    heredoc = any(w.startswith("<<") for s, _ in found for w in s)
    if (heredoc and "guardrails" in text.lower()) or switch.switches(found, text):
        return True
    changed = _folders(found)
    bases = [cwd, *(Path(place(c, cwd)) for c in changed[:4])]
    marks = _marks(found, text)
    simple = not NOT_SIMPLE.search(command)
    named = False
    for segment, targets in found:
        if gitclean.removes(segment, cwd, changed, simple=simple) or _removes_parent(segment, cwd, bases, marks):
            return True
        git = gitclean.call(segment)
        skipped = set(gitclean.excluded_at(git[1])) if git and git[0] in ("clean", "stash") else set()
        offset = len(segment) - len(git[1]) if git else 0
        kept = [w for i, w in enumerate(segment) if i - offset not in skipped]
        named = named or any(mentions(w, cwd) for w in dict.fromkeys([*kept, *targets]))
    if named and not all(_harmless(segment, targets, cwd, text) for segment, targets in found):
        return True
    return _unknown_folder_notes(found)


def _unknown_folder_notes(found: list[tuple[list[str], list[str]]]) -> bool:
    """A session note written after a change to a folder the text cannot tell."""
    unknown = False
    for segment, targets in found:
        name, args = program(segment)
        if name in ("cd", "pushd"):
            unknown = unknown or any(UNRESOLVED.search(a) for a in args)
        elif unknown and any(w.lower().endswith(".seen") for w in [*args, *targets]) and name not in HARMLESS:
            return True
    return False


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


def trust_refused(command: str) -> bool:
    return any(switch.trusts(segments(lex(switch.reworded(text)))) for text in views(command))


def is_protected_path(path: str, root: Path) -> bool:
    """A written path that is a settings folder, a Windows alias of a settings file, a note, or the plugin's own."""
    for base in (root, Path.cwd()):
        for form in (fold(path), real_path(path, base)):
            parts = [_canonical(p) for p in real_path(form, base).split("/")]
            if in_plugin("/".join(parts), base) or parts[-1] == FOLDER or parts[-2:] == [FOLDER, "state"]:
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
