"""The merged `chock` plugin has one skill; every guard's own words are kept in the file it points at."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from bundle_fixtures import ADVISORY_ID, BUNDLE_ID, GATE_ID, GUARD_ID, bundle, make_members

from chock.plugin.bundle_build import CLIENTS, merged_files

SKILL_DIR = Path("skills", "customize-guardrails")
REFERENCE = SKILL_DIR / "references" / "policies.md"
BODY = "## When it refuses\n\nRead the line, then fix it as `notes/fix.md` says.\n\n```\n# not a heading\n```\n"


def _members(tmp_path: Path, *, with_advisory: bool = False) -> list:
    members = make_members(tmp_path, with_advisory=with_advisory)
    own = members[1].policy_dir / "skill"
    (own / "notes").mkdir(parents=True)
    (own / "body.md").write_text(BODY, encoding="utf-8")
    (own / "notes" / "fix.md").write_text("Delete one file by name.\n", encoding="utf-8")
    (own / "check.sh").write_text("echo ok\n", encoding="utf-8")
    return members


def _skills(files: dict[Path, str]) -> list[str]:
    return sorted(p.parts[1] for p in files if p.parts[0] == "skills" and p.name == "SKILL.md")


def _build(tmp_path: Path, client: str, *, fold_advice: bool = True, with_advisory: bool = False) -> dict:
    members = _members(tmp_path, with_advisory=with_advisory)
    return merged_files(client, bundle(members), members, tmp_path, fold_advice=fold_advice)


@pytest.mark.parametrize("client", sorted(CLIENTS))
def test_one_skill_and_every_guard_keeps_its_words_and_files(tmp_path: Path, client: str) -> None:
    files = _build(tmp_path, client)
    assert _skills(files) == ["customize-guardrails"]
    text = files[REFERENCE]
    for member in (GATE_ID, GUARD_ID):
        assert f"\n## {member}\n" in text
        assert f"{member} stands in for a policy." in text
    assert "### When it refuses" in text and "\n# not a heading\n" in text
    assert "### File `notes/fix.md`\n\n~~~~\nDelete one file by name.\n~~~~" in text
    assert files[SKILL_DIR / "references" / GUARD_ID / "check.sh"] == "echo ok\n"
    assert f"`{GUARD_ID}/check.sh`" in text
    assert [p for p in files if p.parts[0] == "skills" and p.name == "fix.md"] == []
    skill = files[SKILL_DIR / "SKILL.md"]
    assert "references/policies.md" in skill
    assert f"| `{GATE_ID}` |" in skill and BUNDLE_ID in skill


def test_nothing_a_member_skill_said_is_lost_but_its_frontmatter(tmp_path: Path) -> None:
    members = _members(tmp_path)
    alone = CLIENTS["claude"].files(members[1].policy_dir, members[1].manifest, tmp_path, folded=False)
    said = alone[Path("skills", GUARD_ID, "SKILL.md")].split("---\n", 2)[2]
    merged_text = merged_files("claude", bundle(members), members, tmp_path, fold_advice=True)[REFERENCE]
    lines = [line.lstrip("#").strip() for line in said.splitlines() if line.strip()]
    assert [line for line in lines if line != GUARD_ID and line not in merged_text] == []


def test_a_selection_plugin_keeps_an_advice_members_own_skill(tmp_path: Path) -> None:
    files = _build(tmp_path, "claude", fold_advice=False, with_advisory=True)
    assert _skills(files) == ["customize-guardrails", ADVISORY_ID]
    assert f"## {ADVISORY_ID}" not in files[REFERENCE]


def test_the_repository_build_folds_advice_too(tmp_path: Path) -> None:
    files = _build(tmp_path, "claude", with_advisory=True)
    assert _skills(files) == ["customize-guardrails"]
    assert f"## {ADVISORY_ID}" in files[REFERENCE]


def test_the_skill_description_stays_within_the_budget(tmp_path: Path) -> None:
    skill = _build(tmp_path, "claude")[SKILL_DIR / "SKILL.md"]
    front = yaml.safe_load(skill.split("---\n", 2)[1])
    assert len(front["description"]) <= 500
    assert "refused" in front["description"]
