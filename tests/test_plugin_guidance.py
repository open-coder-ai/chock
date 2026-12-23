"""`chock-guidance`: the advice policies as text in grouped skills, for every format, with nothing that can run."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from merged_guidance_catalog import (
    ADVICE_IDS,
    GROUPS,
    LONG,
    WARN_IDS,
    catalog,
    write_membership,
)

from chock.plugin import cli as plugin_cli
from chock.plugin import marketplace

ALL_FORMATS = tuple(f for f in plugin_cli.FORMATS)
PLUGIN = "chock-guidance"


def _build(repo: Path, fmt: str, dist: Path, *extra: str) -> int:
    args = ["build", "--repo", str(repo), "--policies-dir", "base", "--format", fmt, "--out-dir", str(dist)]
    return plugin_cli.main([*args, *extra])


def _tree(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return catalog(tmp_path / "catalog")


@pytest.mark.parametrize("fmt", ALL_FORMATS)
def test_every_format_gets_the_texts_and_nothing_that_runs(repo: Path, tmp_path: Path, fmt: str) -> None:
    dist = tmp_path / "dist"
    assert _build(repo, fmt, dist) == 0
    files = _tree(dist / fmt / PLUGIN)
    skills = sorted(p.split("/")[1] for p in files if p.endswith("SKILL.md"))
    assert skills == sorted(g["name"] for g in GROUPS)
    assert not [
        p for p in files if "hook" in p.lower() or p.startswith(("scripts/", "com.github")) or p.endswith(".py")
    ]
    for path, text in files.items():
        if path.endswith(".json"):
            assert "hooks" not in json.loads(text), path
    for group in GROUPS:
        front = yaml.safe_load(files[f"skills/{group['name']}/SKILL.md"].split("---\n", 2)[1])
        assert front["description"] == group["description"]
        for member in group["ids"]:
            text = files[f"skills/{group['name']}/references/{member}.md"]
            assert f"{member} says what to do." in text
            assert f"`references/{member}.md`" in files[f"skills/{group['name']}/SKILL.md"]
    assert _build(repo, fmt, dist, "--check") == 0


def test_warn_gate_members_are_text_and_extra_files_are_kept(repo: Path, tmp_path: Path) -> None:
    assert _build(repo, "claude", tmp_path / "dist") == 0
    files = _tree(tmp_path / "dist" / "claude" / PLUGIN)
    for member in WARN_IDS:
        name = next(g["name"] for g in GROUPS if member in g["ids"])
        assert "warn(content_regex)" in files[f"skills/{name}/references/{member}.md"]
    first = f"skills/{GROUPS[0]['name']}/references/{ADVICE_IDS[0]}.md"
    assert "~~~~\nLook twice.\n~~~~" in files[first]
    manifest = json.loads(files[".claude-plugin/plugin.json"])
    assert manifest["description"] == "Chock's advice policies in one plugin: they advise and do not block."
    assert "+" in manifest["version"]


def test_the_listing_says_it_advises_and_does_not_block(repo: Path, tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    assert _build(repo, "claude", dist) == 0
    args = ["build", "--dist", str(dist), "--tree", "claude", "--url", "https://example.invalid/m.git"]
    assert marketplace.main(args) == 0
    page = (dist / "PLUGINS.md").read_text(encoding="utf-8")
    row = next(line for line in page.splitlines() if line.startswith(f"| [`{PLUGIN}`]"))
    assert "| advises, does not block |" in row
    assert "(./claude/chock-guidance)" in row


def test_the_same_catalog_builds_the_same_bytes(repo: Path, tmp_path: Path) -> None:
    assert _build(repo, "claude", tmp_path / "a") == _build(repo, "claude", tmp_path / "b") == 0
    assert _tree(tmp_path / "a") == _tree(tmp_path / "b")


@pytest.mark.parametrize(
    ("groups", "said"),
    [
        (None, "add a top-level guidance_groups"),
        ([{**GROUPS[0]}, GROUPS[1]], ADVICE_IDS[-1]),
        ([*GROUPS, {"name": "again", "description": LONG, "ids": [ADVICE_IDS[0]]}], ADVICE_IDS[0]),
        ([*GROUPS, {"name": "other", "description": LONG, "ids": ["not-a-member"]}], "not-a-member"),
        ([{**GROUPS[0], "name": "Bad Name"}, *GROUPS[1:]], "Bad Name"),
        ([{**GROUPS[0], "description": " "}, *GROUPS[1:]], GROUPS[0]["name"]),
        ([{**GROUPS[0], "description": "x" * 1025}, *GROUPS[1:]], GROUPS[0]["name"]),
        ([*GROUPS, {**GROUPS[0], "ids": []}], GROUPS[0]["name"]),
    ],
)
def test_wrong_groups_fail_guidance_only(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], groups: list | None, said: str
) -> None:
    write_membership(repo, groups)
    dist = tmp_path / "dist"
    assert _build(repo, "claude", dist) == 2
    output = capsys.readouterr()
    assert said in output.out + output.err
    assert not (dist / "claude" / PLUGIN).exists()
    assert (dist / "claude" / "chock").is_dir() and (dist / "claude" / "chock-scanners").is_dir()
