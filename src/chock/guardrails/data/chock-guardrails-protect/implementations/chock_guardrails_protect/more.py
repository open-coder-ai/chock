"""Refusals added to the floor: each a small test over the same line, none of them ever allows one (stdlib only)."""

from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path

from . import switch
from .names import fold, glob_is, real_path
from .simple import NOT_SIMPLE
from .words import (
    ASSIGNMENT,
    FOLDER,
    GLOB,
    MENTION,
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
     "commit", "rev-parse"}
)  # fmt: skip
_GIT_VALUED = ("-C", "-c", "--git-dir", "--work-tree")
_WRITING = re.compile(r"--out|-o$|-r$|-delete|-exec|-ok|-fprint|-fls|--in-place|-[a-z]*i")
_DELETERS = frozenset(
    {"rm", "rmdir", "rd", "del", "erase", "remove-item", "ri", "trash", "trash-put", "mv", "move-item", "rsync",
     "robocopy"}
)  # fmt: skip
_RECURSIVE = re.compile(r"-(?!force$)[a-qs-z]*r[a-z]*$|--recursive|--delete|--remove|/s$|/mir$|/purge$", re.IGNORECASE)
_LISTERS = frozenset({"ls", "dir", "gci", "get-childitem", "find", "for"})
_HIDDEN = re.compile(r"-[1hilrst]*a[1ahilrst]*|--all|--almost-all|-force|(?:.*/)?\.\*", re.IGNORECASE)
_FILTERS = frozenset({"-name", "-iname", "-path", "-ipath", "-regex", "-empty", "-newer"})
_DRY_RUN = re.compile(r"-(?=[^n]*n)[dfinqxX]*|--dry-run")
_EXCLUDES = re.compile(r"(?:-e|--exclude=?|:!|:\^|:\(exclude[^)]*\))\.?/?\*{0,2}/?\.chock", re.IGNORECASE)
_NAMED = re.compile(r"guardrails|\.chock", re.IGNORECASE)
#: A `find` filter that can reach what a settings folder holds, a session's note among it.
_HELD = re.compile(r"\.chock|guardrails|\.seen|state")
_NOTE = "guardrails-session-on-x.seen"


def _git(words: list[str]) -> tuple[str, list[str]] | None:
    """(subcommand, its arguments) of a segment that runs git, past git's own options."""
    start = next((i for i, w in enumerate(words) if basename(w) == "git"), None)
    if start is None:
        return None
    rest = words[start + 1 :]
    while rest and rest[0].startswith("-"):
        rest = rest[2 if rest[0] in _GIT_VALUED else 1 :]
    return (rest[0], rest[1:]) if rest else ("", [])


def _excluded(args: list[str]) -> list[int]:
    """Where `git clean` or `git stash` is told to leave `.chock` alone, in any spelling of the option."""
    found = []
    for i, word in enumerate(args):
        if _EXCLUDES.match(word):
            found.append(i)
        elif word in ("-e", "--exclude") and i + 1 < len(args) and MENTION.search(args[i + 1]):
            found += [i, i + 1]
    return found


def _git_removes(words: list[str], cwd: Path) -> bool:
    """`git clean` with `-x`, or a clean or stash of untracked files with no exclude for `.chock`."""
    git = _git(words)
    if git is None or git[0] not in ("clean", "stash"):
        return False
    sub, args = git
    flags = [a for a in args[: args.index("--") if "--" in args else len(args)] if a.startswith("-")]
    short = "".join(f[1:].split("e", 1)[0] for f in flags if not f.startswith("--"))
    if sub == "clean":
        if any(_DRY_RUN.fullmatch(f) for f in flags) and "--no-dry-run" not in flags:
            return False
        removes = "x" in short.lower() or not _excluded(args)
    else:
        untracked = set("ua") & set(short) or any(f.startswith(("--i", "--a")) for f in flags)
        removes = bool(untracked) and (not args or args[0] in ("push", "save") or args[0].startswith("-"))
        removes = removes and not _excluded(args)
    return removes and bool(anchors(cwd))


def _harmless(words: list[str], targets: list[str], cwd: Path) -> bool:
    """Whether a segment of a line that names a protected folder only reads."""
    name, args = program(words)
    written = any(UNRESOLVED.search(t) or GLOB.search(t) or mentions(t, cwd) for t in targets)
    assigned = [m[2] for m in map(ASSIGNMENT.match, words[: len(words) - len(args)]) if m]
    if written or any(MENTION.search(v) or mentions(v, cwd) for v in assigned):
        return False
    if name == "git":
        git = _git(words)
        aliased = any("alias." in w for w in words)
        return not aliased and git[0] in _GIT_HARMLESS and not any(a.startswith("--out") for a in git[1])
    if name in ("sed", "find", "tree", "xxd"):
        if name == "sed":
            script = next((a for a in args if not a.startswith("-")), "")
            return "-n" in args and not _WRITING.match(" ".join(args)) and not re.search(r"[wie]", script)
        return not any(_WRITING.match(a) for a in args if a.startswith("-") and not (name == "find" and a == "-iname"))
    return name in HARMLESS


def _targets(name: str, args: list[str]) -> list[str]:
    plain = [a for a in args if not a.startswith("-") and not (len(a) == 2 and a[0] == "/")]  # noqa: PLR2004
    if name in ("mv", "move-item") and len(plain) > 1 and not any(a.startswith(("-t", "--target")) for a in args):
        return plain[:-1]
    return plain


def _finds_held(args: list[str]) -> bool:
    """Whether a `find` filter can pick a settings folder or what it holds."""
    values = [args[i + 1].lower() for i, a in enumerate(args[:-1]) if a in _FILTERS]
    return any(_HELD.search(v) or glob_is(v, FOLDER) or glob_is(v, _NOTE) for v in values)


def _removes_parent(words: list[str], cwd: Path, bases: list[Path], *, hidden: bool, fed: bool) -> bool:
    """A recursive delete, move or mirror of a folder that holds a settings folder or the plugin."""
    start = next((i for i, w in enumerate(words) if basename(w) in _DELETERS or basename(w) == "find"), None)
    if start is None:
        return False
    name, args = basename(words[start]), words[start + 1 :]
    if name == "find":
        held = _finds_held(args)
        acts = "-delete" in args or any(basename(a) in _DELETERS for a in args)
        acts = acts or (held and (fed or any(a.startswith(("-exec", "-ok")) for a in args)))
        first = next((i for i, a in enumerate(args) if a.startswith("-")), len(args))
        reached = held or not _FILTERS & set(args)
        return acts and reached and any(holds(place(a, b), cwd) for a in args[:first] for b in bases)
    if name not in ("mv", "move-item") and not any(_RECURSIVE.match(a) for a in args):
        return False
    targets = _targets(name, args)
    literal = [t for t in targets if t != "{}" and not t.startswith("$")]
    if not literal and hidden and holds(str(cwd), cwd):
        return True
    return any(_reaches(place(target, base), cwd) for target in targets for base in bases)


def _reaches(path: str, cwd: Path) -> bool:
    """Whether a path, or a glob for hidden names in it, takes in a folder that holds what is protected."""
    last = os.path.basename(path)
    if GLOB.search(last):
        return last.startswith(".") and fnmatch.fnmatchcase(FOLDER, last) and holds(os.path.dirname(path), cwd)
    return not UNRESOLVED.search(path) and holds(path, cwd)


def _refused_view(command: str, text: str, cwd: Path) -> bool:
    found = segments(lex(switch.reworded(text)))
    words = expanded([w for s in found for w in s[0]], len(command))
    flat = iter(words)
    found = [([next(flat) for _ in s[0]], s[1]) for s in found]
    if switch.switches(found, text):
        return True
    changed = [place(a, cwd) for w, _ in found for name, args in [program(w)] if name in ("cd", "pushd") for a in args]
    bases = [cwd, *(Path(c) for c in changed[:4])]
    hidden = "dotglob" in text or any(
        program(s)[0] in _LISTERS and any(_HIDDEN.fullmatch(w) for w in s) for s, _ in found
    )
    fed = any(basename(w) in ("xargs", "read") for w in words)
    named = False
    for segment, targets in found:
        if _git_removes(segment, cwd) or _removes_parent(segment, cwd, bases, hidden=hidden, fed=fed):
            return True
        git = _git(segment)
        skipped = set(_excluded(git[1])) if git and git[0] in ("clean", "stash") else set()
        offset = len(segment) - len(git[1]) if git else 0
        kept = [w for i, w in enumerate(segment) if i - offset not in skipped]
        named = named or any(mentions(w, cwd) for w in dict.fromkeys([*kept, *targets]))
    if named and not all(_harmless(segment, targets, cwd) for segment, targets in found):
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


def _adds_only(command: str, cwd: Path) -> bool:
    """A simple line that only runs this plugin's `chock_on.py`, which can turn a guardrail on and nothing else."""
    if not PLUGIN or NOT_SIMPLE.search(command):
        return False
    found = segments(lex(command.replace("\\", "/") if os.name == "nt" else command))
    if len(found) != 1 or found[0][1] or found[0][0][0] not in ("python", "python3", "py") or len(found[0][0]) < 2:  # noqa: PLR2004
        return False
    return os.path.realpath(place(found[0][0][1], cwd)) == os.path.realpath(f"{PLUGIN}/scripts/chock_on.py")


def refused(command: str, cwd: Path) -> bool:
    """Whether a line deletes, moves or writes what the floor does not see, or switches a member."""
    if _adds_only(command, cwd):
        return False
    if "<<" in command and _NAMED.search(command):
        return True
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
