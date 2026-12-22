"""The last version of the per-policy plugins says it is deprecated, and judges exactly as before."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest
import yaml

from chock.plugin.cli import main as plugin_main
from chock.plugin.clients import CLIENTS
from chock.plugin.marketplace import main as marketplace_main

FORMATS = ("agent-plugins", "claude", "copilot", "cursor", "codex", "devin")
MANIFEST_REL = {
    "agent-plugins": "plugin.json",
    "claude": ".claude-plugin/plugin.json",
    "copilot": "plugin.json",
    "cursor": ".cursor-plugin/plugin.json",
    "codex": ".codex-plugin/plugin.json",
    "devin": ".devin-plugin/plugin.json",
}
NOTICE_REL = "notice/notice.sh"
NOTICED = {"claude": "${CLAUDE_PLUGIN_ROOT}", "codex": "${PLUGIN_ROOT}"}
GUARDED = ("block-destructive-commands", "scan-secret-files")
ADVICE = "code-safety"
UNPLACED = "verify-mcp-allowlist"
PUBLISHED = (*GUARDED, ADVICE, UNPLACED, "java-security")
OWN = "my-own-policy"


def _manifest_of(policy_id: str) -> dict:
    return {"id": policy_id, "version": "0.0.8", "description": f"Does {policy_id}.", "artifact": "rule"}


def _policy(repo: Path, policy_id: str) -> Path:
    pack = repo / "policies" / policy_id
    (pack / "implementations").mkdir(parents=True)
    (pack / "manifest.yaml").write_text(yaml.safe_dump(_manifest_of(policy_id)), encoding="utf-8")
    if policy_id in GUARDED:
        (pack / "implementations" / f"{policy_id}.sh").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    return pack


def _build(repo: Path, dist: Path, fmt: str, *extra: str) -> int:
    args = ["build", "--repo", str(repo), "--policies-dir", "policies", "--format", fmt, "--out-dir", str(dist)]
    return plugin_main([*args, *extra])


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    repo = tmp_path_factory.mktemp("repo")
    for policy_id in (*PUBLISHED, OWN):
        _policy(repo, policy_id)
    dist = repo / "dist"
    for fmt in FORMATS:
        assert _build(repo, dist, fmt) == 0
    return repo, dist


def _built_manifest(dist: Path, fmt: str, policy_id: str) -> dict:
    return json.loads((dist / fmt / policy_id / MANIFEST_REL[fmt]).read_text(encoding="utf-8"))


def test_every_published_id_has_a_destination() -> None:
    from chock.plugin import deprecation

    data = deprecation._data()
    policies = data["policies"]
    assert len(policies) == 59
    assert {group for group, _ in policies.values()} == set(data["descriptions"])
    assert all(bool(turn_on) == (group == "chock") for group, turn_on in policies.values())
    assert all(policies[turn_on] == ["chock", turn_on] for group, turn_on in policies.values() if group == "chock")


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize(
    ("policy_id", "lead"),
    [
        ("block-destructive-commands", "turn on `block-destructive-commands` there"),
        ("scan-secret-files", "turn on `scan-secrets` there"),
        (ADVICE, "Deprecated: use the `chock-guidance` plugin."),
        ("java-security", "Deprecated: use the `chock-scanners` plugin."),
        (UNPLACED, "it has no replacement for this policy"),
    ],
)
def test_every_description_leads_with_the_deprecation(built, fmt: str, policy_id: str, lead: str) -> None:
    manifest = _built_manifest(built[1], fmt, policy_id)
    assert manifest["description"].startswith("Deprecated: use the `chock")
    assert lead in manifest["description"]
    assert f"Does {policy_id}." in manifest["description"]
    assert manifest["version"] == "0.0.9", "a client keeps its copy of a version it already has"


def test_a_policy_never_published_is_left_alone(built) -> None:
    for fmt in FORMATS:
        manifest = _built_manifest(built[1], fmt, OWN)
        assert "Deprecated" not in manifest["description"]
        assert manifest["version"] == "0.0.8"
        assert not (built[1] / fmt / OWN / NOTICE_REL).exists()


@pytest.mark.parametrize("fmt", sorted(CLIENTS))
def test_the_bundle_that_chock_install_merges_is_not_marked(built, fmt: str) -> None:
    """`chock install` takes each member unfolded; a person's own combined plugin is not one of the old ones."""
    repo = built[0]
    for policy_id in PUBLISHED:
        pack = repo / "policies" / policy_id
        files = CLIENTS[fmt].files(pack, _manifest_of(policy_id), repo, folded=False)
        assert Path(NOTICE_REL) not in files
        assert not any("Deprecated: use the" in text for text in files.values())


@pytest.mark.parametrize("tree", ["claude", "codex", "cursor"])
def test_the_marketplace_entry_leads_with_it(built, tree: str, tmp_path: Path) -> None:
    shutil.copytree(built[1] / tree, tmp_path / tree)
    assert marketplace_main(["build", "--dist", str(tmp_path), "--tree", tree]) == 0
    index = next(tmp_path.glob(".*-plugin/marketplace.json"))
    entries = {e["name"]: e["description"] for e in json.loads(index.read_text(encoding="utf-8"))["plugins"]}
    assert all(entries[policy_id].startswith("Deprecated: use the `chock") for policy_id in PUBLISHED)
    page = (tmp_path / "PLUGINS.md").read_text(encoding="utf-8")
    assert f"2 enforce in this client, {len(PUBLISHED) - 1} are advisory" in page, "a notice is not enforcement"


def test_the_codex_card_says_it_too(built) -> None:
    card = _built_manifest(built[1], "codex", "block-destructive-commands")["interface"]["shortDescription"]
    assert card.startswith("Deprecated: use the `chock` plugin")


@pytest.mark.parametrize("fmt", FORMATS)
def test_only_clients_with_a_documented_message_get_a_hook(built, fmt: str) -> None:
    for policy_id in PUBLISHED:
        assert (built[1] / fmt / policy_id / NOTICE_REL).exists() == (fmt in NOTICED)


@pytest.mark.parametrize("fmt", sorted(NOTICED))
def test_the_notice_is_one_more_entry_and_changes_no_other(
    built, fmt: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from chock.plugin import deprecation

    repo, dist = built
    data = {**deprecation._data(), "policies": {}}
    monkeypatch.setattr(deprecation, "_data", lambda: data)
    assert _build(repo, tmp_path, fmt) == 0  # the same policies, as they were built before this change
    for policy_id in PUBLISHED:
        before, after = tmp_path / fmt / policy_id, dist / fmt / policy_id
        for path in (p for p in before.rglob("*") if p.is_file()):
            rel = path.relative_to(before).as_posix()
            if rel not in {"hooks/hooks.json", MANIFEST_REL[fmt]}:
                assert (after / rel).read_bytes() == path.read_bytes(), rel
        hooks = json.loads((after / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        (entry,) = hooks.pop("SessionStart")
        assert entry["matcher"] == "startup|resume"
        assert f"{NOTICED[fmt]}/{NOTICE_REL}" in entry["hooks"][0]["command"]
        old = before / "hooks" / "hooks.json"
        assert hooks == (json.loads(old.read_text(encoding="utf-8"))["hooks"] if old.exists() else {})
    if fmt == "codex":
        assert _built_manifest(dist, fmt, ADVICE)["hooks"] == "./hooks/hooks.json"


def test_a_check_of_the_built_tree_is_clean(built) -> None:
    repo, dist = built
    for fmt in FORMATS:
        assert _build(repo, dist, fmt, "--check") == 0


def _start(dist: Path, fmt: str, policy_id: str, state: Path, **env: str) -> subprocess.Popen[str]:
    """The installed hook command as the client runs it: through a shell, its plugin-root token set."""
    root = dist / fmt / policy_id
    hooks = json.loads((root / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    command = hooks["SessionStart"][0]["hooks"][0]["command"]
    base = {**os.environ, "CLAUDE_PLUGIN_ROOT": root.as_posix(), "PLUGIN_ROOT": root.as_posix()}
    base |= {"HOME": str(state), "XDG_STATE_HOME": state.as_posix()} | env
    return subprocess.Popen(command, shell=True, env=base, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def _said(started: list[subprocess.Popen[str]]) -> list[str]:
    said = []
    for process in started:
        out, err = process.communicate(timeout=60)
        assert (process.returncode, err) == (0, "")
        if out:
            said.append(json.loads(out)["systemMessage"])
    return said


@pytest.mark.skipif(os.name == "nt", reason="the command is quoted for git's sh, not cmd.exe")
@pytest.mark.parametrize(("fmt", "market"), [("claude", "chock"), ("codex", "chock-codex")])
def test_all_old_plugins_say_it_once_together(built, fmt: str, market: str, tmp_path: Path) -> None:
    said = _said([_start(built[1], fmt, policy_id, tmp_path) for policy_id in PUBLISHED])
    assert len(said) == 1
    (message,) = said
    lines = message.split("\n")
    assert all(policy_id in lines[0] for policy_id in PUBLISHED)
    replacement = next(line for line in lines if line.startswith("Replacement"))
    assert f"chock@{market}" in replacement and "ships switched off" in replacement
    assert "block-destructive-commands" in replacement and "scan-secrets" in replacement
    assert f"chock-guidance@{market}" in message and f"chock-scanners@{market}" in message
    assert "no replacement for: verify-mcp-allowlist." in message
    assert f"NAME@{market}" in message and "every refusal shows twice" in message
    assert _said([_start(built[1], fmt, policy_id, tmp_path) for policy_id in PUBLISHED]) == []


@pytest.mark.skipif(os.name == "nt", reason="the command is quoted for git's sh, not cmd.exe")
def test_it_speaks_again_the_next_day_and_names_only_what_ran(built, tmp_path: Path) -> None:
    assert len(_said([_start(built[1], "claude", UNPLACED, tmp_path)])) == 1
    state = tmp_path / "chock" / "deprecation" / "claude_code"
    for path in list(state.iterdir()):
        if path.name.startswith("said-"):
            path.rename(state / "said-20000101")
        else:
            path.write_text("20000101 none \n", encoding="utf-8")
    (message,) = _said([_start(built[1], "claude", ADVICE, tmp_path)])
    assert ADVICE in message and UNPLACED not in message
    assert not (state / "said-20000101").exists()


@pytest.mark.skipif(os.name == "nt", reason="the command is quoted for git's sh, not cmd.exe")
@pytest.mark.parametrize("broken", ["HOME", "XDG_STATE_HOME"])
def test_a_notice_that_cannot_keep_count_stays_silent_and_passes(built, broken: str, tmp_path: Path) -> None:
    (tmp_path / "a-file").write_text("", encoding="utf-8")
    value = "" if broken == "HOME" else str(tmp_path / "a-file")
    assert _said([_start(built[1], "claude", ADVICE, tmp_path, **{broken: value})]) == []


def _state(tmp_path: Path) -> Path:
    return tmp_path / "chock" / "deprecation" / "claude_code"


@pytest.mark.skipif(os.name == "nt", reason="the command is quoted for git's sh, not cmd.exe")
@pytest.mark.parametrize("target_text", ['{"hooks": {}}\n', None])
def test_a_link_at_the_plugins_name_is_replaced_not_followed(built, target_text: str | None, tmp_path: Path) -> None:
    target = tmp_path / "settings.json"
    if target_text is not None:
        target.write_text(target_text, encoding="utf-8")
    _state(tmp_path).mkdir(parents=True)
    line = _state(tmp_path) / f"{ADVICE}.plugin"
    line.symlink_to(target)
    (message,) = _said([_start(built[1], "claude", ADVICE, tmp_path)])
    assert ADVICE in message
    assert (target.read_text(encoding="utf-8") if target.exists() else None) == target_text
    assert line.is_file() and not line.is_symlink()


@pytest.mark.skipif(os.name == "nt", reason="the command is quoted for git's sh, not cmd.exe")
def test_a_linked_state_folder_gets_nothing(built, tmp_path: Path) -> None:
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    _state(tmp_path).parent.mkdir(parents=True)
    _state(tmp_path).symlink_to(elsewhere, target_is_directory=True)
    assert _said([_start(built[1], "claude", ADVICE, tmp_path)]) == []
    assert list(elsewhere.iterdir()) == []


@pytest.mark.skipif(os.name == "nt", reason="the command is quoted for git's sh, not cmd.exe")
def test_a_link_among_the_lines_read_is_skipped(built, tmp_path: Path) -> None:
    today = time.strftime("%Y%m%d")
    planted = tmp_path / "planted"
    planted.write_text(f"{today} none \n", encoding="utf-8")
    _state(tmp_path).mkdir(parents=True)
    (_state(tmp_path) / "planted-name.plugin").symlink_to(planted)
    (message,) = _said([_start(built[1], "claude", ADVICE, tmp_path)])
    assert ADVICE in message and "planted-name" not in message


def test_the_script_runs_no_eval() -> None:
    from chock.plugin import deprecation

    script = (deprecation._DATA / "deprecation-notice.sh").read_text(encoding="utf-8")
    assert not re.search(r"\beval\b", script)
