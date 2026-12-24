"""A repository last synced before 1.0: one entry per policy, timeout 30. Check reports drift, sync rewrites it.

The fixture is built (hooks installed unfolded, then every 45 s timeout set to 30), not copied from an old repository.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest
from conftest import baseline_policy, init_repo

from chock import cli, vendors
from chock.hooks import multi_wiring
from chock.hooks.in_agent_install import WIRED_VENDORS, installed_policy_ids
from chock.scaffold.recompile import compiled_differences, recompile
from chock.toggles import recompile_main

POLICIES = ("block-destructive-commands", "block-no-verify")
AGENTS = sorted(vendors.CHOCK_AGENT)
TIMEOUT = re.compile(r'(\btimeout(?:Sec)?"?\s*[:=]\s*)45(000)?\b')
FOREIGN = {"matcher": "Bash", "hooks": [{"type": "command", "command": "./my-own-linter.sh", "timeout": 7}]}
CLAUDE = vendors.config_path("claude_code")


def _config(vendor: str) -> str:
    return ".github/hooks/chock.json" if vendor in vendors.AGENT_HOOKS_VENDORS else vendors.config_path(vendor)


def _age(path: Path) -> None:
    path.write_text(TIMEOUT.sub(r"\g<1>30\g<2>", path.read_text(encoding="utf-8")), encoding="utf-8")


def _compiled(root: Path) -> list[Path]:
    return [p for p in (root / ".chock" / "compiled").rglob("*") if p.is_file()]


def _configs(root: Path) -> list[Path]:
    return [p for p in {root / _config(v) for v in WIRED_VENDORS} if p.is_file()]


def _synced(root: Path) -> Path:
    init_repo(root)
    for policy in POLICIES:
        shutil.copytree(baseline_policy(policy), root / ".agents" / "policies" / policy)
    recompile(root, AGENTS)
    return root


@pytest.fixture(scope="module")
def templates(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """`old`: compiled and configs as before 1.0. `fragments`: only the compiled tree is old."""
    old = tmp_path_factory.mktemp("old")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(multi_wiring, "collapse_list", lambda _root, _vendor, _event, entries, _kept, **_kw: entries)
        _synced(old)
    fragments = _synced(tmp_path_factory.mktemp("fragments"))
    for path in [*_compiled(old), *_configs(old), *_compiled(fragments)]:
        _age(path)
    return {"old": old, "fragments": fragments}


@pytest.fixture(params=["old", "fragments", "old-one-entry-absent"])
def repo(request: pytest.FixtureRequest, templates: dict[str, Path], tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    shutil.copytree(templates[request.param.split("-")[0]], root, symlinks=True)
    config = root / CLAUDE
    doc = json.loads(config.read_text(encoding="utf-8"))
    if request.param == "old-one-entry-absent":
        ours = next(e for e in doc["hooks"]["PreToolUse"] if POLICIES[0] in json.dumps(e))
        doc["hooks"]["PreToolUse"].remove(ours)
    doc["hooks"]["PreToolUse"].append(FOREIGN)
    config.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return root


@pytest.mark.parametrize("vendor", WIRED_VENDORS)
def test_asking_what_is_installed_does_not_raise(repo: Path, vendor: str) -> None:
    assert installed_policy_ids(repo, vendor) <= set(POLICIES)


@pytest.mark.parametrize("vendor", ["claude_code", "vscode_copilot", "codex_cli", "mistral_vibe"])
def test_an_old_entry_that_is_not_verbatim_in_the_config_is_not_installed(
    templates: dict[str, Path], tmp_path: Path, vendor: str
) -> None:
    root = tmp_path / "repo"
    shutil.copytree(templates["fragments"], root, symlinks=True)
    assert installed_policy_ids(root, vendor) == set()


def test_drift_is_reported_for_every_vendor_beside_each_other(repo: Path) -> None:
    diffs = compiled_differences(repo, AGENTS)
    for vendor in ("claude_code", "cursor", "codex_cli"):
        assert f"differs: {_config(vendor)}" in diffs


def test_check_fails_normally_and_names_sync(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["check", "--repo", str(repo)]) != 0
    out = "".join(capsys.readouterr())
    assert "compiled_drift" in out
    assert "chock sync" in out
    assert "Traceback" not in out


def test_sync_rewrites_the_old_entries_and_check_is_then_clean(repo: Path) -> None:
    assert recompile_main(["--repo", str(repo)]) == 0

    assert not compiled_differences(repo, AGENTS)
    for path in [*_compiled(repo), *_configs(repo)]:
        assert not re.search(r'timeout(?:Sec)?"?\s*[:=]\s*30(000)?\b', path.read_text(encoding="utf-8")), path
    entries = json.loads((repo / CLAUDE).read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    assert FOREIGN in entries
    assert "--guard" not in json.dumps(entries), "an old per-policy entry is left"
    commands = [h["command"] for e in entries for h in e["hooks"] if ".chock/bin/" in h["command"]]
    assert len(commands) == len(set(commands))
    for vendor in WIRED_VENDORS:
        assert set(POLICIES) <= installed_policy_ids(repo, vendor), vendor
