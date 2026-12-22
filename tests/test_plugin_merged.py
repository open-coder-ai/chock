"""`chock plugin build` adds the three merged plugins when the catalog holds `plugins/membership.yaml`."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from bundle_fixtures import ADVISORY_ID, GATE_ID, GUARD_ID, make_members

from chock.plugin import cli as plugin_cli
from chock.plugin import deprecation, marketplace, merged

CLIENT_FORMATS = ("claude", "codex", "copilot", "cursor", "devin")
MERGED = ("chock", "chock-guidance", "chock-scanners")
SCANNER_ID = "demo-scanner"
MEMBERSHIP = {
    "schema": 1,
    "chock": [{"id": GUARD_ID, "recommended": True}, {"id": GATE_ID, "recommended": False}],
    "chock-guidance": [{"id": ADVISORY_ID}],
    "chock-scanners": [{"id": SCANNER_ID}],
    "none": [],
}
NOTICES = {"demo-old": ["chock", GUARD_ID], "demo-old-advice": ["chock-guidance", ""], "demo-gone": ["none", ""]}


def _write_membership(repo: Path, doc: dict) -> None:
    path = repo / "plugins" / "membership.yaml"
    path.parent.mkdir(exist_ok=True)
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")


def _catalog(root: Path) -> Path:
    """The three fixture policies under `base/`, and a scanner outside it, as the real catalog keeps some."""
    for member in make_members(root / "authoring", with_advisory=True):
        shutil.copytree(member.policy_dir, root / "base" / member.id)
    outside = root / "compliance" / SCANNER_ID
    shutil.copytree(root / "base" / GATE_ID, outside)
    manifest = yaml.safe_load((outside / "manifest.yaml").read_text(encoding="utf-8"))
    manifest |= {"id": SCANNER_ID, "name": SCANNER_ID, "lifecycle": {"status": "production"}}
    (outside / "manifest.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    entries = [{"id": SCANNER_ID, "path": f"compliance/{SCANNER_ID}"}]
    (root / "registry.yaml").write_text(yaml.safe_dump({"policies": entries}), encoding="utf-8")
    return root


@pytest.fixture
def notices(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[str]]:
    found = dict(NOTICES)
    monkeypatch.setattr(deprecation, "replacements", lambda: found)
    return found


@pytest.fixture
def repo(tmp_path: Path, notices: dict) -> Path:
    catalog = _catalog(tmp_path / "catalog")
    _write_membership(catalog, MEMBERSHIP)
    return catalog


def _build(repo: Path, fmt: str, dist: Path, *extra: str) -> int:
    args = ["build", "--repo", str(repo), "--policies-dir", "base", "--format", fmt, "--out-dir", str(dist)]
    return plugin_cli.main([*args, *extra])


def _tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def _member_list(plugin: Path) -> dict:
    return json.loads((plugin / "scripts" / "chock_bundle.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("fmt", CLIENT_FORMATS)
def test_each_client_gets_three_plugins_with_every_member_off(repo: Path, tmp_path: Path, fmt: str) -> None:
    dist = tmp_path / "dist"
    assert _build(repo, fmt, dist) == 0
    for name in MERGED:
        listed = _member_list(dist / fmt / name)
        assert listed["default"] == "off", name
        assert [m["id"] for m in listed["members"]] == [e["id"] for e in MEMBERSHIP[name]], name
        assert [m["recommended"] for m in listed["members"]] == [
            e.get("recommended", False) for e in MEMBERSHIP[name]
        ], name
    assert _member_list(dist / fmt / "chock")["members"][0]["label"].startswith("draft; ")
    assert _member_list(dist / fmt / "chock-scanners")["members"][0]["label"].startswith("production; ")
    assert any("chock-guardrails-protect" in path for path in _tree(dist / fmt / "chock"))
    assert _build(repo, fmt, dist, "--check") == 0


@pytest.mark.parametrize("fmt", ("agent-plugins", *CLIENT_FORMATS))
def test_the_per_policy_output_does_not_change(repo: Path, tmp_path: Path, fmt: str) -> None:
    with_file, without = tmp_path / "with", tmp_path / "without"
    assert _build(repo, fmt, with_file) == 0
    (repo / "plugins" / "membership.yaml").unlink()
    assert _build(repo, fmt, without) == 0
    before = _tree(without / fmt)
    after = {p: c for p, c in _tree(with_file / fmt).items() if p.split("/")[0] not in MERGED}
    assert before and after == before


def test_two_builds_are_identical_and_a_changed_member_changes_the_version(repo: Path, tmp_path: Path) -> None:
    first, second, third = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    assert _build(repo, "claude", first) == _build(repo, "claude", second) == 0
    assert _tree(first) == _tree(second)

    def version(dist: Path) -> str:
        manifest = dist / "claude" / "chock" / ".claude-plugin" / "plugin.json"
        return json.loads(manifest.read_text(encoding="utf-8"))["version"]

    script = repo / "base" / GUARD_ID / "implementations" / f"{GUARD_ID}.py"
    script.write_text(script.read_text(encoding="utf-8") + "# changed\n", encoding="utf-8")
    assert _build(repo, "claude", third) == 0
    assert version(first) != version(third)


def test_check_sees_a_drifted_merged_plugin(repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    dist = tmp_path / "dist"
    assert _build(repo, "claude", dist) == 0
    (dist / "claude" / "chock" / "scripts" / "chock_bundle.json").write_text("{}\n", encoding="utf-8")
    assert _build(repo, "claude", dist, "--check") == 1
    assert "differs: chock/scripts/chock_bundle.json" in capsys.readouterr().out


def test_every_mismatch_with_the_deprecation_notices_is_refused(
    repo: Path, tmp_path: Path, notices: dict, capsys: pytest.CaptureFixture[str]
) -> None:
    notices["demo-wrong-member"] = ["chock", ADVISORY_ID]
    notices["demo-wrong-plugin"] = ["chock-extras", GUARD_ID]
    dist = tmp_path / "dist"
    assert _build(repo, "claude", dist) == 2
    said = capsys.readouterr()
    assert "demo-wrong-member" in said.out + said.err
    assert "demo-wrong-plugin" in said.out + said.err
    assert not dist.exists()


def test_a_member_the_catalog_lacks_is_refused(repo: Path, tmp_path: Path) -> None:
    _write_membership(repo, {**MEMBERSHIP, "chock-scanners": [{"id": "demo-missing"}]})
    assert _build(repo, "claude", tmp_path / "dist") == 2


def test_a_member_a_client_cannot_build_is_named_and_left_out(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    real = merged.CLIENTS["claude"]

    def files(policy_dir: Path, manifest: dict, root: Path, *, folded: bool = True) -> dict:
        if manifest["id"] == GATE_ID and not folded:
            msg = "no such gate here"
            raise ValueError(msg)
        return real.files(policy_dir, manifest, root, folded=folded)

    monkeypatch.setitem(merged.CLIENTS, "claude", merged.CLIENTS["claude"].__class__(**{**vars(real), "files": files}))
    dist = tmp_path / "dist"
    assert _build(repo, "claude", dist) == 0
    assert f"claude/chock: left out {GATE_ID}: no such gate here" in capsys.readouterr().out
    assert [m["id"] for m in _member_list(dist / "claude" / "chock")["members"]] == [GUARD_ID]


def test_a_narrowed_build_emits_no_merged_plugin(repo: Path, tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    assert _build(repo, "claude", dist, "--policy", GATE_ID) == 0
    assert not (dist / "claude" / "chock").exists()


@pytest.mark.parametrize("tree", ("claude", "codex", "cursor", "devin"))
def test_the_index_and_repo_files_list_the_merged_plugins_first(repo: Path, tmp_path: Path, tree: str) -> None:
    dist = tmp_path / "dist"
    assert _build(repo, tree, dist) == 0
    args = ["build", "--dist", str(dist), "--tree", tree, "--url", "https://example.invalid/m.git"]
    assert marketplace.main(args) == 0
    assert marketplace.main([*args, "--check"]) == 0
    listed = [*MERGED, *sorted((GATE_ID, GUARD_ID, ADVISORY_ID))]
    if tree == "devin":
        root = json.loads((dist / ".devin-plugin" / "plugin.json").read_text(encoding="utf-8"))
        assert [p["path"].split("/")[1] for p in root["optionalPlugins"]] == listed
    else:
        index = next(dist.glob(".*-plugin/marketplace.json"))
        assert [p["name"] for p in json.loads(index.read_text(encoding="utf-8"))["plugins"]] == listed
    page = (dist / "PLUGINS.md").read_text(encoding="utf-8")
    assert page.index("| [`chock`]") < page.index("| [`chock-scanners`]") < page.index(f"| [`{ADVISORY_ID}`]")
    assert "**3 policies are published here" in page
    llms = (dist / "llms.txt").read_text(encoding="utf-8")
    assert llms.index("- [chock]") < llms.index(f"- [{ADVISORY_ID}]")


def test_the_real_notices_agree_with_the_catalog_membership_names() -> None:
    """The ids chock-catalog's membership file lists, as of its schema 1: every notice's turn-on target is in it."""
    chock = """  # noqa: SIM905 -- the ids read as the file lists them
    scan-secretsblock-secret-store-reads protect-test-integrity block-no-verify protect-main-branch
    protect-ci-workflows pin-github-actions block-destructive-commands protect-agent-config agent-devenv-autoexec
    verify-dependency-exists lockfile-integrity compromised-package-ioc registry-config package-lifecycle-scripts
    block-unpinned-agent-components agent-permissions-scan block-invisible-unicode protect-commit-privacy
    block-persistence-shapes ask-credential-switching block-unguarded-agent-spawn block-unapproved-egress
    block-curl-pipe-sh task-scope limit-diff-size block-test-skips scan-suppression-markers guard-deletion
    scan-secrets-prompt""".split()  # noqa: SIM905 -- the ids read as the membership file lists them
    plugins = [
        merged.Plugin("chock", tuple(chock), ()),
        merged.Plugin("chock-guidance", (), ()),
        merged.Plugin("chock-scanners", (), ()),
    ]
    assert merged.mismatches(plugins) == []
