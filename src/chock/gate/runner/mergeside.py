"""Gate runner: at a merge commit, the paths this change only takes from origin's default branch."""

from __future__ import annotations

import os
import re
from pathlib import Path

from .context import GateContext
from .gitparse import ListingError

# >>> gate.py 31
#: The refs that hold what the server's default branch holds. Never a local branch, and never origin/HEAD:
#: a local branch can carry commits no hook saw, and `git remote set-head` points origin/HEAD anywhere.
_DEFAULT_REFS = ("refs/remotes/origin/main", "refs/remotes/origin/master")
#: A full object id; anything else in MERGE_HEAD is not read.
_OBJECT_ID_RE = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
#: git names each side of a merge it is about to commit itself: MERGE_HEAD is not written yet there.
_GITHEAD = "GITHEAD_"
_NO_REPLACE = "--no-replace-objects"


def _commit_id(ctx: GateContext, ref: str) -> str:
    return ctx._git(_NO_REPLACE, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").strip()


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


def _taken_from(ctx: GateContext, head: str, default: str) -> set[str]:
    """Paths `head` changed, this branch did not, and the index holds as both `head` and `default` do."""
    bases = ctx._git(_NO_REPLACE, "merge-base", "--all", "HEAD", head).split()
    if not bases:
        return set()
    one_sided = set.intersection(*(_differs(ctx, base, head) - _differs(ctx, base, "HEAD") for base in bases))
    return one_sided - _differs(ctx, "--cached", head) - _differs(ctx, "--cached", default)


def _hiding(ctx: GateContext, taken: set[str]) -> set[str]:
    """Those of `taken` git pairs with a file that is not: setting one aside would take that file's deletion with it."""
    listed = ctx._listing("diff", "--cached", "-M", "--name-status", "--diff-filter=R", options=(_NO_REPLACE,))
    return {new for old, new in zip(listed[1::3], listed[2::3], strict=True) if old not in taken}


def merged_from_default(ctx: GateContext) -> set[str]:
    """Paths whose whole change is the merge bringing in what origin's default branch already holds."""
    taken: set[str] = set()
    try:
        for head in _merge_heads(ctx):
            for ref in _DEFAULT_REFS:
                default = _commit_id(ctx, ref)
                if default and ctx._git(_NO_REPLACE, "merge-base", head, default).strip() == head:
                    taken |= _taken_from(ctx, head, default)
        return taken - _hiding(ctx, taken) if taken else taken
    except ListingError:
        return set()
