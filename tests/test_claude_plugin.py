"""Claude-format packaging: layout, verbatim copies, and the fail-posture statement."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from conftest import guarded_launch
from multi_support import argvs, folded_members

from chock.gate import runtime_bundle
from chock.plugin.build import build_skill
from chock.plugin.claude import (
    POSTURE_ADVISORY,
    POSTURE_ENFORCED,
    build_claude_plugin,
    claude_plugin_differences,
    claude_plugin_files,
)
from chock.plugin.cli import main as plugin_main

GUARD_MANIFEST = {
    "id": "acme-block-destructive-commands",
    "name": "Block Destructive Commands",
    "version": "0.0.1",
    "description": "Block rm -rf and friends before they run.",
    "artifact": "hook",
    "enforcement": "block",
    "provenance": {
        "author": "chock-core",
        "license": "Apache-2.0",
        "source_repo": "https://github.com/open-coder-ai/chock",
    },
}

RULE_MANIFEST = {
    "id": "acme-code-safety",
    "name": "Code Safety Rule",
    "version": "0.0.1",
    "description": "Advisory rule with no gate.",
    "artifact": "rule",
    "enforcement": "advise",
    "rule": {"text": "never(commit): secrets|keys|tokens"},
}

GUARD_BODY = "#!/usr/bin/env bash\nexit 0  # test fixture guard\n"


@pytest.fixture
def policy(tmp_path: Path):
    def _make(manifest: dict, guard: bool = False) -> Path:
        pack = tmp_path / ".agents" / "policies" / manifest["id"]
        pack.mkdir(parents=True)
        (pack / "manifest.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
        if guard:
            impl = pack / "implementations"
            impl.mkdir()
            (impl / f"{manifest['id']}.sh").write_text(GUARD_BODY, encoding="utf-8")
        return pack

    return _make


def test_guard_policy_ships_hooks_adapter_and_guard(policy, tmp_path: Path) -> None:
    pack = policy(GUARD_MANIFEST, guard=True)
    out = tmp_path / "dist" / "claude" / "acme-block-destructive-commands"
    build_claude_plugin(pack, GUARD_MANIFEST, tmp_path, out)

    hooks = json.loads((out / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    entry = hooks["hooks"]["PreToolUse"][0]
    assert entry["matcher"] == "Bash|PowerShell"
    command = entry["hooks"][0]["command"]
    assert "${CLAUDE_PLUGIN_ROOT}/scripts/claude_code.py" in command
    head = guarded_launch("${CLAUDE_PLUGIN_ROOT}/scripts/launch.sh") + '"${CLAUDE_PLUGIN_ROOT}/scripts/claude_code.py"'
    members = folded_members(command, head, lambda rel: (out / rel).read_text(encoding="utf-8"))
    assert argvs(members) == [["--guard", "scripts/acme-block-destructive-commands.sh"]]


def test_adapter_and_guard_are_verbatim_copies(policy, tmp_path: Path) -> None:
    """Byte-identity is the contract, not similarity."""
    pack = policy(GUARD_MANIFEST, guard=True)
    out = tmp_path / "out"
    build_claude_plugin(pack, GUARD_MANIFEST, tmp_path, out)

    source = runtime_bundle.render("claude_code")
    assert (out / "scripts" / "claude_code.py").read_text(encoding="utf-8") == source
    assert (out / "scripts" / "acme-block-destructive-commands.sh").read_text(encoding="utf-8") == GUARD_BODY


def test_descriptions_state_the_fail_posture(policy, tmp_path: Path) -> None:
    guarded = policy(GUARD_MANIFEST, guard=True)
    bare = policy(RULE_MANIFEST)

    guarded_manifest = claude_plugin_files(guarded, GUARD_MANIFEST, tmp_path)[Path(".claude-plugin/plugin.json")]
    bare_manifest = claude_plugin_files(bare, RULE_MANIFEST, tmp_path)[Path(".claude-plugin/plugin.json")]

    assert POSTURE_ENFORCED in json.loads(guarded_manifest)["description"]
    assert POSTURE_ADVISORY in json.loads(bare_manifest)["description"]
    assert "fail-open" in POSTURE_ENFORCED and "fail-closed" in POSTURE_ENFORCED
    assert "Python" in POSTURE_ENFORCED and "bash" in POSTURE_ENFORCED


def test_rule_policy_gets_no_hooks_or_scripts(policy, tmp_path: Path) -> None:
    """A policy with no guard must not grow one in packaging."""
    pack = policy(RULE_MANIFEST)
    files = claude_plugin_files(pack, RULE_MANIFEST, tmp_path)
    assert set(files) == {Path(".claude-plugin/plugin.json"), Path("skills/acme-code-safety/SKILL.md")}


def test_advisory_skill_is_the_shared_builder_output(policy, tmp_path: Path) -> None:
    """A guardless policy's skill is the shared builder's output, unmodified."""
    pack = policy(RULE_MANIFEST)
    files = claude_plugin_files(pack, RULE_MANIFEST, tmp_path)
    assert files[Path("skills/acme-code-safety/SKILL.md")] == build_skill(pack, RULE_MANIFEST, tmp_path)


def test_enforcing_package_skill_does_not_call_itself_advisory(policy, tmp_path: Path) -> None:
    """The packaged skill must not contradict the hook shipped beside it."""
    pack = policy(GUARD_MANIFEST, guard=True)
    skill = claude_plugin_files(pack, GUARD_MANIFEST, tmp_path)[Path("skills/acme-block-destructive-commands/SKILL.md")]
    assert "advisory: the client reading it has no mechanism to enforce it" not in skill
    assert "enforced in this client by a PreToolUse hook" in skill
    assert "`chock sync`" in skill, "repo-wide enforcement still has to be pointed at"


def test_output_is_byte_stable(policy, tmp_path: Path) -> None:
    pack = policy(GUARD_MANIFEST, guard=True)
    out = tmp_path / "out"
    build_claude_plugin(pack, GUARD_MANIFEST, tmp_path, out)
    first = {p: p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}
    build_claude_plugin(pack, GUARD_MANIFEST, tmp_path, out)
    assert {p: p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()} == first


def test_check_detects_drift_and_writes_nothing(policy, tmp_path: Path) -> None:
    pack = policy(GUARD_MANIFEST, guard=True)
    out = tmp_path / "out"
    assert claude_plugin_differences(pack, GUARD_MANIFEST, tmp_path, out), "unbuilt tree should read as missing"
    assert not out.exists(), "--check must not create the tree it reports as missing"

    build_claude_plugin(pack, GUARD_MANIFEST, tmp_path, out)
    assert not claude_plugin_differences(pack, GUARD_MANIFEST, tmp_path, out)

    (out / "hooks" / "hooks.json").write_text("{}", encoding="utf-8")
    assert any("differs" in d for d in claude_plugin_differences(pack, GUARD_MANIFEST, tmp_path, out))


def test_cli_claude_format_requires_out_dir(policy, tmp_path: Path, capsys) -> None:
    """In-place claude output is refused, not defaulted."""
    policy(GUARD_MANIFEST, guard=True)
    assert plugin_main(["build", "--repo", str(tmp_path), "--format", "claude"]) == 2
    assert "--out-dir" in capsys.readouterr().err


def test_cli_builds_a_distribution_tree(policy, tmp_path: Path) -> None:
    policy(GUARD_MANIFEST, guard=True)
    policy(RULE_MANIFEST)
    dist = tmp_path / "dist"

    assert plugin_main(["build", "--repo", str(tmp_path), "--format", "all", "--out-dir", str(dist)]) == 0
    for plugin_id in ("acme-block-destructive-commands", "acme-code-safety"):
        claude_root = dist / "claude" / plugin_id
        assert (claude_root / ".claude-plugin" / "plugin.json").exists()
        assert (claude_root / "skills" / plugin_id / "SKILL.md").exists()
        assert not (claude_root / "plugin.json").exists(), "the generic manifest lives in its own tree"

        generic_root = dist / "agent-plugins" / plugin_id
        assert (generic_root / "plugin.json").exists()
        assert (generic_root / "skills" / plugin_id / "SKILL.md").exists()
        assert not (generic_root / "hooks").exists(), "the standard defines no hooks"
    assert (dist / "claude" / "acme-block-destructive-commands" / "hooks" / "hooks.json").exists()
    assert not (dist / "claude" / "acme-code-safety" / "hooks").exists()

    assert plugin_main(["build", "--repo", str(tmp_path), "--format", "all", "--out-dir", str(dist), "--check"]) == 0
    (dist / "agent-plugins" / "acme-code-safety" / "plugin.json").write_text("{}", encoding="utf-8")
    assert plugin_main(["build", "--repo", str(tmp_path), "--format", "all", "--out-dir", str(dist), "--check"]) == 1


def test_losing_a_guard_removes_its_hook(policy, tmp_path: Path) -> None:
    """A policy that stops shipping a guard must stop shipping the hook that ran it."""
    pack = policy(GUARD_MANIFEST, guard=True)
    out = tmp_path / "out"
    build_claude_plugin(pack, GUARD_MANIFEST, tmp_path, out)
    assert (out / "hooks" / "hooks.json").exists()

    (pack / "implementations" / "acme-block-destructive-commands.sh").unlink()
    assert claude_plugin_differences(pack, GUARD_MANIFEST, tmp_path, out), "check reports the stale hook"

    build_claude_plugin(pack, GUARD_MANIFEST, tmp_path, out)
    assert not (out / "hooks").exists(), "the hook is gone, not merely unreferenced"
    assert not (out / "scripts").exists()
    assert not claude_plugin_differences(pack, GUARD_MANIFEST, tmp_path, out)


def test_check_reports_a_stale_hook_without_deleting_it(policy, tmp_path: Path) -> None:
    """`--check` judges; it does not repair. A check that fixed what it measured could not fail."""
    pack = policy(GUARD_MANIFEST, guard=True)
    out = tmp_path / "out"
    build_claude_plugin(pack, GUARD_MANIFEST, tmp_path, out)
    (pack / "implementations" / "acme-block-destructive-commands.sh").unlink()

    assert any("stale" in d for d in claude_plugin_differences(pack, GUARD_MANIFEST, tmp_path, out))
    assert (out / "hooks" / "hooks.json").exists(), "check must not delete what it reports"


def test_a_removed_policy_stops_being_published(policy, tmp_path: Path) -> None:
    """A withdrawn policy must leave the distribution, or the yank procedure fails silently."""
    policy(GUARD_MANIFEST, guard=True)
    bare = policy(RULE_MANIFEST)
    dist = tmp_path / "dist"
    assert plugin_main(["build", "--repo", str(tmp_path), "--format", "all", "--out-dir", str(dist)]) == 0
    assert (dist / "claude" / "acme-code-safety").is_dir()

    shutil.rmtree(bare)
    assert plugin_main(["build", "--repo", str(tmp_path), "--format", "all", "--out-dir", str(dist), "--check"]) == 1

    assert plugin_main(["build", "--repo", str(tmp_path), "--format", "all", "--out-dir", str(dist)]) == 0
    assert not (dist / "claude" / "acme-code-safety").exists()
    assert not (dist / "agent-plugins" / "acme-code-safety").exists()
    assert (dist / "claude" / "acme-block-destructive-commands").is_dir(), "the surviving policy is untouched"


def test_duplicate_policy_ids_are_refused(policy, tmp_path: Path, capsys) -> None:
    """Two folders declaring one id would package into one directory, the second winning."""
    policy(GUARD_MANIFEST, guard=True)
    twin = dict(RULE_MANIFEST)
    twin["id"] = "acme-block-destructive-commands"
    pack = tmp_path / ".agents" / "policies" / "a-different-folder"
    pack.mkdir(parents=True)
    (pack / "manifest.yaml").write_text(yaml.safe_dump(twin), encoding="utf-8")

    dist = tmp_path / "dist"
    assert plugin_main(["build", "--repo", str(tmp_path), "--format", "all", "--out-dir", str(dist)]) == 2
    assert "duplicate policy id" in capsys.readouterr().err


@pytest.mark.parametrize("manifest", [GUARD_MANIFEST, RULE_MANIFEST])
def test_manifest_carries_the_documented_homepage(policy, tmp_path: Path, manifest: dict) -> None:
    """Claude's plugins reference documents `homepage` (String, documentation URL)."""
    files = claude_plugin_files(policy(manifest, guard=manifest is GUARD_MANIFEST), manifest, tmp_path)
    assert json.loads(files[Path(".claude-plugin/plugin.json")])["homepage"] == "https://chock.sh"
