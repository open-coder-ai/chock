"""Gate runner: at a merge commit, the paths this change only takes from origin's default branch."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from .context import _GIT, GateContext
from .gitparse import ListingError

# >>> gate.py 31
#: The server's default branch, `master` only where there is no `main`. Never a local branch, and never origin/HEAD:
#: a local branch can carry commits no hook saw, and `git remote set-head` points origin/HEAD anywhere.
_DEFAULT_REFS = ("refs/remotes/origin/main", "refs/remotes/origin/master")
#: A full object id; anything else in MERGE_HEAD is not read.
_OBJECT_ID_RE = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
#: git names each side of a merge it is about to commit itself: MERGE_HEAD is not written yet there.
_GITHEAD = "GITHEAD_"
_NO_REPLACE = "--no-replace-objects"
#: Above these, no three-way result is computed and the files are judged as before.
_MERGE_FILES = 100
_MERGE_CHARS = 200_000
_REGULAR = frozenset({"100644", "100755"})


def _commit_id(ctx: GateContext, ref: str) -> str:
    return ctx._git(_NO_REPLACE, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").strip()


def _default_commit(ctx: GateContext) -> str:
    """The commit of the first default ref that exists, by its exact name: `rev-parse` would also take a local
    branch or tag spelled like it."""
    for ref in _DEFAULT_REFS:
        found = ctx._git("show-ref", "--verify", "--hash", ref).strip()
        if found:
            return _commit_id(ctx, found)
    return ""


def _merge_heads(ctx: GateContext) -> list[str]:
    """The other parents of the merge being committed; none when there is no merge or any entry is unreadable."""
    where = ctx._git("rev-parse", "--git-path", "MERGE_HEAD").strip()
    if not where:
        return []
    try:
        heads = Path(ctx.repo_root, where).read_text(encoding="ascii").split()
    except FileNotFoundError:
        heads = [name.removeprefix(_GITHEAD) for name in os.environ if name.startswith(_GITHEAD)]
    except (OSError, UnicodeDecodeError):
        return []
    if all(_OBJECT_ID_RE.fullmatch(head) and _commit_id(ctx, head) == head for head in heads):
        return heads
    return []


def _differs(ctx: GateContext, *revs: str) -> set[str]:
    """Paths that differ between two revisions, or between one and the index (`--cached`)."""
    return set(ctx._listing("diff", *revs, "--name-only", "--no-renames", options=(_NO_REPLACE,)))


def _run(ctx: GateContext, *args: str) -> bytes | None:
    """git's output as bytes; None when it does not exit 0."""
    try:
        proc = subprocess.run(  # noqa: S603 -- reading blobs and merging copies of them
            [_GIT, _NO_REPLACE, *args], cwd=str(ctx.repo_root), capture_output=True, check=False
        )
    except OSError:
        return None
    return proc.stdout if proc.returncode == 0 else None


def _modes(ctx: GateContext, *revs: str) -> dict[str, tuple[str, str]]:
    """{path: (mode before, mode after)} for every path that differs."""
    tokens = ctx._listing("diff", *revs, "--raw", "--no-renames", options=(_NO_REPLACE,))
    return {path: (meta.split()[0][1:], meta.split()[1]) for meta, path in zip(tokens[::2], tokens[1::2], strict=True)}


def _same_mode(path: str, ours: dict, theirs: dict, index: dict) -> bool:
    """Whether the index holds `path` as the regular file the merge would make of both sides' modes."""
    if path not in index:
        return False
    base, mine = ours[path]
    other = theirs[path][1]
    return {mine, other} <= _REGULAR and index[path][1] == (other if other != base else mine)


def _clean_merge(ctx: GateContext, path: str, base: str, head: str) -> bool:
    """Whether the index holds exactly git's own conflict-free three-way result: nothing was edited by hand."""
    names = ("HEAD", base, head, ":0")
    blobs = [_run(ctx, "cat-file", "blob", f"{rev}:{path}") for rev in names]
    if any(blob is None or len(blob) > _MERGE_CHARS for blob in blobs):
        return False
    with tempfile.TemporaryDirectory(prefix="chock-merge-") as scratch:
        sides = [Path(scratch, side) for side in ("ours", "base", "theirs")]
        for side, blob in zip(sides, blobs, strict=False):
            side.write_bytes(blob)
        return _run(ctx, "merge-file", "-p", "-q", *map(str, sides)) == blobs[-1]


def _taken_from(ctx: GateContext, head: str, default: str, wanted: set[str]) -> set[str]:
    """Paths `head` changed whose index entry is what the merge alone gives and `default` still holds.

    This branch did not touch them, or (one merge base, a `wanted` path) the index is the clean three-way result.
    """
    bases = ctx._git(_NO_REPLACE, "merge-base", "--all", "HEAD", head).split()
    if not bases:
        return set()
    theirs = [_differs(ctx, base, head) for base in bases]
    ours = [_differs(ctx, base, "HEAD") for base in bases]
    one_sided = set.intersection(*(t - o for t, o in zip(theirs, ours, strict=True)))
    taken = one_sided - _differs(ctx, "--cached", head) - _differs(ctx, "--cached", default)
    both = wanted & theirs[0] & ours[0] - _differs(ctx, head, default) if len(bases) == 1 else set()
    if both and len(both) <= _MERGE_FILES:
        base = bases[0]
        modes = (_modes(ctx, base, "HEAD"), _modes(ctx, base, head), _modes(ctx, "--cached", base))
        taken |= {path for path in both if _same_mode(path, *modes) and _clean_merge(ctx, path, base, head)}
    return taken


def _lines_of(ctx: GateContext, spec: str) -> Counter | None:
    blob = _run(ctx, "cat-file", "blob", spec)
    return None if blob is None else Counter(blob.decode("utf-8", "replace").splitlines())


def removed_by_parent(ctx: GateContext, paths: list[str]) -> dict[str, Counter]:
    """{path: lines} the merge's one other parent removed from it, and origin's default branch still lacks.

    Only with one merge base, a parent on that branch and a regular file: else nothing, and every line counts.
    """
    try:
        default = _default_commit(ctx)
        heads = _merge_heads(ctx) if default else []
        if len(heads) != 1 or ctx._git(_NO_REPLACE, "merge-base", heads[0], default).strip() != heads[0]:
            return {}
        bases = ctx._git(_NO_REPLACE, "merge-base", "--all", "HEAD", heads[0]).split()
        if len(bases) != 1:
            return {}
        index = _modes(ctx, "--cached", bases[0])
        found = {}
        for path in [p for p in paths if p in index and index[p][1] in _REGULAR][:_MERGE_FILES]:
            was, theirs, now = (_lines_of(ctx, f"{rev}:{path}") for rev in (bases[0], heads[0], default))
            if was is not None and theirs is not None and now is not None:
                found[path] = (was - theirs) & (was - now)
    except (ListingError, OSError):
        return {}
    return found


def _hiding(ctx: GateContext, taken: set[str]) -> set[str]:
    """Those of `taken` git pairs with a file that is not: setting one aside would take that file's deletion with it."""
    listed = ctx._listing("diff", "--cached", "-M", "--name-status", "--diff-filter=R", options=(_NO_REPLACE,))
    return {new for old, new in zip(listed[1::3], listed[2::3], strict=True) if old not in taken}


def merged_from_default(ctx: GateContext, wanted: set[str]) -> set[str]:
    """Paths whose whole change is the merge bringing in what origin's default branch already holds.

    `wanted` bounds the files both sides changed that are worth merging again to see.
    """
    try:
        default = _default_commit(ctx)
        taken: set[str] = set()
        for head in _merge_heads(ctx) if default else []:
            if ctx._git(_NO_REPLACE, "merge-base", head, default).strip() == head:
                taken |= _taken_from(ctx, head, default, wanted)
        return taken - _hiding(ctx, taken) if taken else taken
    except (ListingError, OSError):
        return set()
