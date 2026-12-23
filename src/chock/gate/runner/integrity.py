"""Gate runner: the `test_integrity` kind, weakened tests in the change being judged."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

from .actor import _waiver_pattern
from .constants import AGENT_COMMIT_EVENT, HEAD_WAIVER_EVENTS, TOOL_USE_EVENT
from .context import GateContext, GateResult
from .mergeside import merged_from_default, removed_by_parent
from .testpy import too_deep
from .testrules import (
    _HELPER_EXTS,
    deleted_subject,
    empty_package_marker,
    file_uncollected,
    go_renamed_away,
    holds_no_test,
    renamed_away,
    returns_early,
    rows_removed,
    seen_restructure,
)
from .testtext import masked, neutral, neutral_map, relative_imports

# >>> gate.py 10
_DOC_RE = re.compile(r"\.(?:md|mdx|rst|adoc)$|(?:^|/)docs?/", re.IGNORECASE)
#: Where an ask stops the change or reaches a person. At ci and the turn's end it would pass, so those block.
_ASKING_EVENTS = frozenset({"commit", "push", AGENT_COMMIT_EVENT, TOOL_USE_EVENT})
#: Where the change is the index, which a merge in progress may have filled.
_MERGE_EVENTS = frozenset({"commit", AGENT_COMMIT_EVENT})
_ASK_MESSAGE = (
    "Tests were removed or moved and the change does not prove it harmless. Each line below says what was seen. "
    "Confirm the same cases are still tested."
)
#: A deleted file has no line to carry a waiver, so a person confirms it with `CHOCK_ALLOW`.
_DELETED_MESSAGE = (
    "Test files were deleted and nothing else was found. A person confirms that the deletions are right; "
    "a deleted file has no line to carry a waiver."
)
#: Above this many files a side is not analysed, so the work never grows past what plain counting costs.
_FILE_LIMIT = 100
_EXPECTED_MESSAGE = (
    "A test's expected value changed and no product file did. Confirm the new value is right. Any product edit "
    "in the same change silences this check, so it does not show the value is right."
)


def _lines(paths: list[str], read: Callable[[str], list[str]]) -> tuple[dict[str, range], list[str]]:
    """Every path's lines as `read` gives them, in one list, with each path's span of it."""
    spans: dict[str, range] = {}
    texts: list[str] = []
    for path in paths:
        found = read(path)
        spans[path] = range(len(texts), len(texts) + len(found))
        texts += found
    return spans, texts


def _waived(index: int, line: str, waivers: set[int], head: frozenset[str] | None) -> bool:
    """A waiver on `line` counts unless `head` is given and the line is not already committed."""
    return index in waivers and (head is None or line in head)


def _spent(excuses: Counter | None, line: str) -> bool:
    """Whether one of `excuses` covers `line`, using it up: each excuses one lost copy."""
    if not (excuses and excuses[line] > 0):
        return False
    excuses[line] -= 1
    return True


@dataclass
class _Change:
    """One change's test files, their two sides, and the other files it touches."""

    deleted: list[str]
    files: list[str]
    #: Non-test, non-doc files: every one the change holds, those it edits, and those it deletes.
    product: list[str]
    edited: list[str]
    code_deleted: list[str]
    old: dict[str, str] = field(default_factory=dict)
    new: dict[str, str] = field(default_factory=dict)
    #: False above the file limit: no file is read, and only the changed lines are counted, as written.
    analysed: bool = True


def _read(ctx: GateContext, params: dict, event: str, hits: Callable) -> _Change:
    deleted, changed = ctx.staged_paths("D"), ctx.staged_paths("ACMRT")
    every = [path for path in ctx.changed_paths() if not path.startswith(".chock/")]
    paths = sorted({*deleted, *changed, *every})
    tests = {paths[i] for i in hits([(params["test_path_regex"], paths)])[0]}
    #: What a merge only takes from origin's default branch was judged there; a range or a write has no merge.
    merged = merged_from_default(ctx, tests) if event in _MERGE_EVENTS and not ctx.base else set()
    product = [path for path in every if path not in tests and not _DOC_RE.search(path)]
    change = _Change(
        deleted=[path for path in deleted if path in tests - merged],
        files=[path for path in changed if path in tests - merged],
        product=product,
        edited=[path for path in product if path in changed],
        code_deleted=[path for path in deleted if path in product],
    )
    change.analysed = len(change.files) + len(change.deleted) <= _FILE_LIMIT
    change.old = {path: ctx.head_blob(path) if change.analysed else "" for path in change.files}
    change.new = {path: ctx.staged_blob(path) if change.analysed else "" for path in change.files}
    return change


def _sides(
    ctx: GateContext, change: _Change, added: tuple[dict, list[str]], removed: tuple[dict, list[str]]
) -> tuple[list[str], list[str]]:
    """The changed lines with comments and imports set aside, each side read in the language its path names."""
    plain_added, plain_removed = list(added[1]), list(removed[1])
    for path in change.files if change.analysed else []:
        for out, (spans, lines), name, side in (
            (plain_added, added, path, change.new),
            (plain_removed, removed, ctx.renamed_from(path), change.old),
        ):
            span = spans[path]
            out[span.start : span.stop] = neutral(name, [lines[n] for n in span], neutral_map(name, side[path]))
    return plain_added, plain_removed


def _dropped_imports(ctx: GateContext, change: _Change, files: list[str]) -> list[str]:
    """Modules a test file loaded by relative path and no longer does."""
    found = []
    for path in files if change.analysed else []:
        was = relative_imports(ctx.renamed_from(path), change.old[path])
        for gone in sorted(was - relative_imports(path, change.new[path])):
            found.append(f"{path}: no longer imports {gone}, which may register tests")
    return found


def _deletions(ctx: GateContext, change: _Change) -> tuple[list[str], list[str]]:
    """(refused, asked) deleted test files."""
    if not change.analysed:
        return [f"{path}: test file deleted" for path in change.deleted], []
    refused, asked = [], []
    for path in change.deleted:
        if ctx.empty_before(path):
            continue
        text = ctx.head_blob(path) if path.rsplit(".", 1)[-1] in _HELPER_EXTS else ""
        if empty_package_marker(path, text):
            continue
        subject = deleted_subject(path, change.code_deleted)
        if subject:
            asked.append(f"{path}: test file deleted along with {subject}")
        elif holds_no_test(path, text):
            asked.append(f"{path}: code under a test path deleted, which a test may have relied on")
        else:
            refused.append(f"{path}: test file deleted")
    return refused, asked


def _stopped(ctx: GateContext, change: _Change, files: list[str]) -> tuple[list[str], list[str]]:
    """(refused, asked) tests still in the change that no longer run."""
    refused: list[str] = []
    for path in files:
        was = ctx.renamed_from(path)
        refused += returns_early(path, change.old[path], change.new[path])
        if path.endswith("_test.go"):
            refused += [f"{path}: {why}" for why in go_renamed_away(change.old[path], change.new[path])]
        if was != path and file_uncollected(was, path, change.new[path]):
            refused.append(f"{path}: renamed from {was}, which the test runner no longer collects")
    python = [path for path in files if path.endswith(".py")]
    old, new = [(p, change.old[p]) for p in python], [(p, change.new[p]) for p in python]
    rows, asked = rows_removed(old, new)
    if rows and any(path.endswith(".py") for path in change.edited):
        rows, asked = [], asked + [f"{row}; product code changed too" for row in rows]
    refused += [
        f"{path}: nested too deeply to read, so removed tests cannot be seen"
        for path in python
        if too_deep(change.new[path]) and not too_deep(change.old[path])
    ]
    return refused + renamed_away(old, new) + rows, asked


def _removed_code(ctx: GateContext, paths: tuple[str, ...]) -> list[str]:
    """The lines `paths` lose, comments set aside; none above the file limit, so nothing there explains a removal."""
    found: list[str] = []
    for path in paths if len(paths) <= _FILE_LIMIT else ():
        found += neutral(path, ctx.removed_lines(path), neutral_map(path, ctx.head_blob(path)))
    return found


def _changed_values(path: str, added: list[str], removed: list[str]) -> list[str]:
    """An assertion removed and added back with only its literals different."""
    owed = Counter(masked(line) for line in removed)
    gone = {line.strip() for line in removed}
    matches = []
    for line in added:
        key = masked(line)
        if owed[key] and line.strip() not in gone:
            owed[key] -= 1
            matches.append(f"{path}: expected value changed: {line.strip()}")
    return matches


def _weakened(ctx: GateContext, params: dict, event: str, hits: Callable) -> GateResult:
    """The verdict on one change; `hits` runs patterns under the gate's deadline."""
    pragma = _waiver_pattern(params, event)
    agent = event in HEAD_WAIVER_EVENTS
    change = _read(ctx, params, event, hits)
    added_spans, added = _lines(change.files, ctx.net_added_lines)
    removed_spans, removed = _lines(change.files, ctx.removed_lines)
    plain_added, plain_removed = _sides(ctx, change, (added_spans, added), (removed_spans, removed))
    assertion, dummy_pattern = params["assertion_pattern"], params.get("dummy_assertion_pattern")
    jobs = [(assertion, plain_added), (assertion, plain_removed), (pragma, added), (pragma, removed)]
    jobs.append((dummy_pattern, added))
    asserted_added, asserted_removed, waived_added, waived_removed, dummy = hits(jobs)

    heads = {path: frozenset(ctx.committed_blob(path).splitlines()) if agent else None for path in change.files}
    files = [p for p in change.files if not any(_waived(n, added[n], waived_added, heads[p]) for n in added_spans[p])]
    gone_files, asked = _deletions(ctx, change)
    stopped, unsure = _stopped(ctx, change, files)
    refused, asked = gone_files + stopped, asked + unsure + _dropped_imports(ctx, change, files)
    #: Lines a merge's parent itself removed from a file still judged are not this commit's loss.
    excused = removed_by_parent(ctx, files) if event in _MERGE_EVENTS and not ctx.base and change.analysed else {}
    gained: list[str] = []
    lost: list[str] = []
    values: list[str] = []
    for path in files:
        more = [plain_added[n] for n in added_spans[path] if n in asserted_added]
        fewer = [
            plain_removed[n]
            for n in removed_spans[path]
            if n in asserted_removed
            and not _waived(n, removed[n], waived_removed, heads[path])
            and not _spent(excused.get(path), removed[n])
        ]
        gained += more
        lost += fewer
        values += _changed_values(path, more, fewer)
        if any(n in dummy for n in added_spans[path]):
            refused.append(f"{path}: vacuous assertion added")
    if len(lost) > len(gained):
        counted = f"assertions removed across tests: {len(lost)} removed, {len(gained)} added"
        product = _removed_code(ctx, (*change.edited, *change.code_deleted))
        inside = [plain_added[n] for path in files for n in added_spans[path]]
        #: An assertion that only moved cancels out of both sides, so one still in the new files counts as surviving.
        held = set()
        for path in files:
            text = change.new[path]
            held.update(neutral(path, text.split("\n"), neutral_map(path, text)))
        surviving = gained + [line for line in lost if line.strip() in held]
        gone = change.code_deleted if len(change.code_deleted) <= _FILE_LIMIT else []
        why = seen_restructure(inside, surviving, lost, product, gone) if change.analysed else None
        if why:
            asked.append(f"{counted}; {why}")
        else:
            refused.append(counted)
    values = values if params.get("ask_on_changed_expected") and not change.product else []
    answerable = event in _ASKING_EVENTS and not ctx.turn_end
    confirmable = [] if event == TOOL_USE_EVENT else gone_files  # a tool use has no commit to confirm
    return _result(refused, asked, values, deleted=confirmable, answerable=answerable)


def _result(
    refused: list[str], asked: list[str], values: list[str], *, deleted: list[str], answerable: bool
) -> GateResult:
    """Block what is refused, and what is only asked where no answer can come; else ask, or allow.

    A block for deleted files and nothing else is one a person can confirm.
    """
    if answerable and refused and refused == deleted and not (asked or values):
        return GateResult(allowed=False, message=_DELETED_MESSAGE, matches=refused, confirmable=True)
    if not answerable:
        refused, asked, values = refused + asked + values, [], []
    if refused:
        return GateResult(allowed=False, matches=refused + asked)
    if not (asked or values):
        return GateResult(allowed=True)
    message = " ".join(text for text, on in ((_ASK_MESSAGE, asked), (_EXPECTED_MESSAGE, values)) if on)
    return GateResult(allowed=False, verdict="ask", message=message, matches=asked + values)
