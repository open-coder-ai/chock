"""Gate runner: the `test_integrity` kind, weakened tests in the change being judged."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

from .actor import _waiver_pattern
from .constants import HEAD_WAIVER_EVENTS
from .context import GateContext, GateResult
from .testpy import Run, forgiven, standing_in
from .testrules import (
    file_uncollected,
    go_renamed_away,
    holds_a_test,
    is_data,
    orphaned_lines,
    removed_names,
    renamed_away,
    returns_early,
    rows_removed,
    tests_the_deleted,
)
from .testtext import masked, neutral, neutral_map

# >>> gate.py 10
_DOC_RE = re.compile(r"\.(?:md|mdx|rst|adoc)$|(?:^|/)docs?/", re.IGNORECASE)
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


@dataclass
class _Change:
    """One change's test files, their two sides and their changed lines."""

    deleted: list[str]
    files: list[str]
    code_deleted: list[str]
    code: list[str]
    product: bool
    old: dict[str, str] = field(default_factory=dict)
    new: dict[str, str] = field(default_factory=dict)


def _read(ctx: GateContext, params: dict, hits: Callable) -> _Change:
    deleted, changed = ctx.staged_paths("D"), ctx.staged_paths("ACMRT")
    every = [path for path in ctx.changed_paths() if not path.startswith(".chock/")]
    paths = sorted({*deleted, *changed, *every})
    tests = {paths[i] for i in hits([(params["test_path_regex"], paths)])[0]}
    code = [path for path in every if path not in tests and not _DOC_RE.search(path)]
    change = _Change(
        deleted=[path for path in deleted if path in tests],
        files=[path for path in changed if path in tests],
        code_deleted=[path for path in deleted if path not in tests],
        code=code,
        product=bool(code),
    )
    change.old = {path: ctx.head_blob(path) for path in change.files}
    change.old |= {path: "" if is_data(path) else ctx.head_blob(path) for path in change.deleted}
    change.new = {path: ctx.staged_blob(path) for path in change.files}
    return change


def _asserting(hits: Callable, pattern: str, change: _Change, lines: list[str]) -> set[str]:
    """Which of `lines` and of every test file's neutral lines the assertion pattern matches."""
    every = list(lines)
    for path, text in (*change.old.items(), *change.new.items()):
        every += neutral(path, text.split("\n"), neutral_map(path, text))
    return {every[i].strip() for i in hits([(pattern, every)])[0]}


def _deletions(change: _Change, asserting: set[str], orphaned: set[str]) -> list[str]:
    matches = []
    for path in change.deleted:
        lines = neutral(path, change.old[path].split("\n"), neutral_map(path, change.old[path]))
        if holds_a_test(path, lines, asserting) and not tests_the_deleted(path, change.code_deleted):
            stated = [line.strip() for line in lines if line.strip() in asserting]
            if not (stated and all(line in orphaned for line in stated)):
                matches.append(f"{path}: test file deleted")
    return matches


def _stopped(ctx: GateContext, change: _Change, files: list[str]) -> list[str]:
    """Tests still in the change that no longer run."""
    matches: list[str] = []
    for path in files:
        old, new = change.old[path], change.new[path]
        matches += returns_early(path, old, new)
        if path.endswith("_test.go"):
            matches += [f"{path}: {reason}" for reason in go_renamed_away(old, new)]
        was = ctx.renamed_from(path)
        if was != path and file_uncollected(was, path, new):
            matches.append(f"{path}: renamed from {was}, which the test runner no longer collects")
    return matches


def _changed_values(path: str, added: list[str], removed: list[str]) -> list[str]:
    """An assertion removed and added back with only its literals different."""
    owed = Counter(masked(line) for line in removed)
    matches = []
    for line in added:
        key = masked(line)
        if owed[key] and line.strip() not in {r.strip() for r in removed}:
            owed[key] -= 1
            matches.append(f"{path}: expected value changed: {line.strip()}")
    return matches


def _weakened(ctx: GateContext, params: dict, event: str, hits: Callable) -> GateResult:
    """The verdict on one change; `hits` runs patterns under the gate's deadline."""
    pragma = _waiver_pattern(params, event)
    agent = event in HEAD_WAIVER_EVENTS
    change = _read(ctx, params, hits)
    added_spans, added = _lines(change.files, ctx.net_added_lines)
    removed_spans, removed = _lines(change.files, ctx.removed_lines)
    dummy_pattern = params.get("dummy_assertion_pattern")
    jobs = [(pragma, added), (pragma, removed), (dummy_pattern, added)]
    waived_added, waived_removed, dummy = hits(jobs)
    plain_added, plain_removed = [""] * len(added), [""] * len(removed)
    for path in change.files:
        for out, spans, lines, side in (
            (plain_added, added_spans, added, change.new),
            (plain_removed, removed_spans, removed, change.old),
        ):
            span = spans[path]
            out[span.start : span.stop] = neutral(path, [lines[n] for n in span], neutral_map(path, side[path]))
    asserting = _asserting(hits, params["assertion_pattern"], change, [*plain_added, *plain_removed])

    heads = {path: frozenset(ctx.committed_blob(path).splitlines()) if agent else None for path in change.files}
    files = [p for p in change.files if not any(_waived(n, added[n], waived_added, heads[p]) for n in added_spans[p])]
    old = [(p, change.old[p]) for p in files if p.endswith(".py")]
    new = [(p, change.new[p]) for p in files if p.endswith(".py")]
    runs = (Run(old, asserting), Run(new, asserting))
    gone = removed_names(
        [(ctx.head_blob(p), ctx.staged_blob(p)) for p in (*change.code, *change.code_deleted) if p.endswith(".py")]
    )
    every_old = [(p, t) for p, t in change.old.items() if p.endswith(".py")]
    orphaned = orphaned_lines(every_old, new, gone)
    covered = forgiven(*runs)
    stand_ins = standing_in(*runs, {line.strip() for line in plain_removed if line.strip() in covered})

    matches = _deletions(change, asserting, orphaned) + _stopped(ctx, change, files) + renamed_away(old, new)
    if rows_removed(old, new, runs, gone):
        matches.append("parametrize rows removed: fewer cases run")
    added_count = removed_count = 0
    values: list[str] = []
    for path in files:
        gained = [plain_added[n] for n in added_spans[path] if plain_added[n] in asserting]
        lost = [
            plain_removed[n]
            for n in removed_spans[path]
            if plain_removed[n] in asserting and not _waived(n, removed[n], waived_removed, heads[path])
        ]
        python = path.endswith(".py")
        added_count += sum(1 for line in gained if not (python and line.strip() in stand_ins))
        removed_count += sum(1 for line in lost if not (python and line.strip() in covered | orphaned))
        values += _changed_values(path, gained, lost)
        if any(n in dummy for n in added_spans[path]):
            matches.append(f"{path}: vacuous assertion added")
    if removed_count > added_count:
        matches.append(f"assertions removed across tests: {removed_count} removed, {added_count} added")
    if not matches and values and params.get("ask_on_changed_expected") and not change.product:
        return GateResult(allowed=False, verdict="ask", message=_EXPECTED_MESSAGE, matches=values)
    return GateResult(allowed=not matches, matches=matches)
