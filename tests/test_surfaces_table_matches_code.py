"""The surfaces table on docs/enforcement-surfaces.md lists exactly the surfaces the code defines."""

from __future__ import annotations

import re
from pathlib import Path

from chock.compile.surface_kinds import Surface

DOC = Path(__file__).resolve().parents[1] / "docs" / "enforcement-surfaces.md"
NUMBERS = {9: "nine", 10: "ten", 11: "eleven", 12: "twelve"}


def _table_surfaces() -> list[str]:
    text = DOC.read_text(encoding="utf-8")
    start = "| Surface | Determinism | Bypassable? | What it is |"
    assert start in text, "the surfaces table is gone or its header changed"
    table = start + text.split(start)[1].split("\n\n")[0]
    names = []
    for line in table.splitlines()[2:]:
        match = re.match(r"\|\s*`([^`]+)`\s*\|", line)
        assert match, f"surfaces table row not parsed: {line[:60]!r}"
        names.append(match.group(1))
    return names


def test_table_lists_exactly_the_surfaces_the_code_defines() -> None:
    listed = _table_surfaces()
    assert len(listed) == len(set(listed)), f"a surface is listed twice: {listed}"
    assert set(listed) == {s.value for s in Surface}, (
        f"the table lists {sorted(listed)}, the code defines {sorted(s.value for s in Surface)}"
    )


def test_heading_counts_the_surfaces_the_code_defines() -> None:
    text = DOC.read_text(encoding="utf-8")
    word = NUMBERS[len(Surface)]
    assert f"## The {word} surfaces" in text, f"the heading must say '{word}', the code defines {len(Surface)}"
