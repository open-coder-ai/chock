"""What happens today when a plugin built by chock 1.4 is replaced by one built now. Pinned, not decided.

A 1.4 selection marks nothing as recommended, and a 1.4 choice file is the one `chock bundle` wrote and recorded.
A member the file does not turn on stops judging after the rebuild. Whether it should is the owner's decision.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_bundle_off_by_default import O, R, World, choice

from chock.guardrails import cli


@pytest.mark.parametrize(
    ("file", "judging"),
    [
        (None, set()),
        (choice(off=(O,)), set()),
        (choice(R, off=(O,)), {R}),
        (choice(R), {R}),
    ],
    ids=["no-file", "one-off", "one-on-one-off", "one-on"],
)
def test_after_the_rebuild_only_a_member_the_old_file_turns_on_judges(
    tmp_path: Path, file: str | None, judging: set
) -> None:
    world = World(tmp_path, recommended=())
    if file is not None:
        cli.record(world.write("user", file))
    said = world.start("s1")
    assert world.on("s1") == judging
    assert f"{len(judging)} of 2 guardrails on" in said
    assert ("To turn one on, name it" in said) == (not judging)
    assert "older" not in said and "upgrade" not in said, "nothing says the plugin changed"
