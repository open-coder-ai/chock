"""A per-policy plugin carries only what its policy brings: no notice, and the policy's own description."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from chock.plugin.cli import main as plugin_main

#: Published ids, one guarded and one advice only: the withdrawn notice marked published ids and no others.
POLICIES = ("block-destructive-commands", "agent-discipline")


def _policy(root: Path, policy_id: str) -> str:
    """Write the policy under `root/base/` and return the description it declares."""
    pack = root / "base" / policy_id
    (pack / "implementations").mkdir(parents=True)
    description = f"{policy_id} stands in for a catalog policy."
    manifest = {"id": policy_id, "version": "0.0.8", "description": description, "artifact": "rule"}
    (pack / "manifest.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    if policy_id == "block-destructive-commands":
        (pack / "implementations" / f"{policy_id}.sh").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    return description


@pytest.mark.parametrize("fmt", ("agent-plugins", "claude", "codex", "copilot", "cursor", "devin"))
def test_a_per_policy_plugin_says_nothing_about_replacing_itself(tmp_path: Path, fmt: str) -> None:
    declared = {policy_id: _policy(tmp_path, policy_id) for policy_id in POLICIES}
    dist = tmp_path / "dist"
    args = ["build", "--repo", str(tmp_path), "--policies-dir", "base", "--format", fmt, "--out-dir", str(dist)]
    assert plugin_main(args) == 0
    for policy_id, description in declared.items():
        plugin = dist / fmt / policy_id
        files = [p for p in plugin.rglob("*") if p.is_file()]
        assert files
        assert not [p for p in files if "notice" in p.relative_to(plugin).parts]
        hooks = [p.read_text(encoding="utf-8") for p in files if p.name.startswith("hooks") and p.suffix == ".json"]
        assert not [text for text in hooks if "sessionstart" in text.lower()]
        manifest = json.loads(next(p for p in files if p.name == "plugin.json").read_text(encoding="utf-8"))
        assert manifest["description"].startswith(description)
        assert manifest.get("version", "0.0.8") == "0.0.8"
