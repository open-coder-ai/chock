"""README.md keeps the note on reading a stranger's code, with its three points, after Install."""

from __future__ import annotations

from pathlib import Path

README = Path(__file__).resolve().parents[1] / "README.md"
TITLE = "> **Is it a stranger's code?**"
POINTS = (
    "> - Know where the code comes from and what it is, before you start.",
    "> - Open it in a throwaway place, such as a container or a cloud session, not beside your own files and keys.",
    "> - Keep this plugin up to date.",
)


def test_note_sits_after_install_with_its_three_points() -> None:
    text = README.read_text(encoding="utf-8")
    install = text.split("\n## Install\n", 1)[1].split("\n## ", 1)[0]
    assert TITLE in install
    note = install[install.index(TITLE) :].split("\n\n", 1)[0].splitlines()
    for point in POINTS:
        assert point in note, point
