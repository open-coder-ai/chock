"""Marketplace index emission: derived-only, byte-identical mirrors, loud on empty."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from chock.plugin.cli import FORMATS
from chock.plugin.cli import main as plugin_main
from chock.plugin.marketplace import CATALOG_PAGE, DESCRIPTION, INDEX_PATHS, LOCKFILE_NAME
from chock.plugin.marketplace import main as marketplace_main

MANIFESTS = [
    {
        "id": "acme-block-destructive-commands",
        "name": "Block Destructive Commands",
        "version": "0.0.2",
        "description": "Block rm -rf and friends before they run.",
        "artifact": "hook",
        "enforcement": "block",
    },
    {
        "id": "acme-code-safety",
        "name": "Code Safety Rule",
        "version": "0.0.1",
        "description": "Advisory rule with no gate.",
        "artifact": "rule",
        "enforcement": "advise",
        "rule": {"text": "never(commit): secrets"},
    },
]


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    """A built distribution tree: two policies rendered by the real plugin CLI."""
    for manifest in MANIFESTS:
        pack = tmp_path / ".agents" / "policies" / manifest["id"]
        pack.mkdir(parents=True)
        (pack / "manifest.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
        if manifest["artifact"] == "hook":
            impl = pack / "implementations"
            impl.mkdir()
            (impl / f"{manifest['id']}.sh").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    out = tmp_path / "dist"
    assert plugin_main(["build", "--repo", str(tmp_path), "--format", "all", "--out-dir", str(out)]) == 0
    return out


def test_both_index_paths_carry_identical_bytes(dist: Path) -> None:
    assert marketplace_main(["build", "--dist", str(dist)]) == 0
    contents = [(dist / rel).read_bytes() for rel in INDEX_PATHS]
    assert contents[0] == contents[1]
    assert len(INDEX_PATHS) == 2


def test_entries_are_derived_from_the_built_manifests(dist: Path) -> None:
    marketplace_main(["build", "--dist", str(dist)])
    index = json.loads((dist / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))

    assert index["name"] == "chock"
    assert index["description"] == DESCRIPTION
    assert "advisory" in DESCRIPTION, "the caveat belongs in the first thing a user reads"
    assert [e["name"] for e in index["plugins"]] == ["acme-block-destructive-commands", "acme-code-safety"], "sorted"
    for entry in index["plugins"]:
        assert entry["source"] == f"./claude/{entry['name']}"
        built = json.loads(
            (dist / "claude" / entry["name"] / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        assert entry["description"] == built["description"], "the index repeats the manifest, never rewrites it"
        assert entry["version"] == built["version"]


def test_check_detects_drift_and_missing(dist: Path, capsys) -> None:
    assert marketplace_main(["build", "--dist", str(dist), "--check"]) == 1, "missing index fails the check"
    assert not (dist / ".claude-plugin" / "marketplace.json").exists(), "--check must write nothing"

    marketplace_main(["build", "--dist", str(dist)])
    assert marketplace_main(["build", "--dist", str(dist), "--check"]) == 0

    (dist / ".github" / "plugin" / "marketplace.json").write_text("{}", encoding="utf-8")
    assert marketplace_main(["build", "--dist", str(dist), "--check"]) == 1
    assert "differs" in capsys.readouterr().out


def test_empty_tree_refuses_to_index(tmp_path: Path, capsys) -> None:
    assert marketplace_main(["build", "--dist", str(tmp_path)]) == 2
    assert "refusing to write an empty index" in capsys.readouterr().err
    for rel in INDEX_PATHS:
        assert not (tmp_path / rel).exists()


def test_output_is_byte_stable(dist: Path) -> None:
    marketplace_main(["build", "--dist", str(dist)])
    first = [(dist / rel).read_bytes() for rel in INDEX_PATHS]
    marketplace_main(["build", "--dist", str(dist)])
    assert [(dist / rel).read_bytes() for rel in INDEX_PATHS] == first


def test_lockfile_content_addresses_every_published_directory(dist: Path) -> None:
    """One sha256 per plugin directory, across every format tree."""
    import json as _json

    marketplace_main(["build", "--dist", str(dist)])
    lock = _json.loads((dist / LOCKFILE_NAME).read_text(encoding="utf-8"))

    assert lock["lockfile_version"] == 2
    expected = {f"{fmt}/{manifest['id']}" for fmt in FORMATS for manifest in MANIFESTS}
    assert set(lock["plugins"]) == expected, "every tree is covered, not just the one the index points at"
    assert all(len(h) == 64 for h in lock["plugins"].values())
    assert (
        lock["plugins"]["claude/acme-block-destructive-commands"]
        != lock["plugins"]["agent-plugins/acme-block-destructive-commands"]
    ), "the same policy in two formats is two different artifacts"


def test_check_catches_a_tampered_plugin_directory(dist: Path) -> None:
    """The lockfile must fail when content changes, not only when the index does."""
    marketplace_main(["build", "--dist", str(dist)])
    assert marketplace_main(["build", "--dist", str(dist), "--check"]) == 0

    guard = dist / "claude" / "acme-block-destructive-commands" / "scripts" / "acme-block-destructive-commands.sh"
    guard.write_text("#!/usr/bin/env bash" + chr(10) + "exit 0  # tampered" + chr(10), encoding="utf-8")
    assert marketplace_main(["build", "--dist", str(dist), "--check"]) == 1


def test_catalog_page_is_generated_not_typed(dist: Path) -> None:
    """A page that counts its own contents goes stale the moment a policy is added."""
    marketplace_main(["build", "--dist", str(dist)])
    body = (dist / CATALOG_PAGE).read_text(encoding="utf-8")

    assert "2 policies are published here: 1 enforce in this client, 1 are advisory." in body
    assert "[`acme-block-destructive-commands`](" in body, "each name links to its catalog page"
    assert "chock-catalog/blob/main/docs/acme-block-destructive-commands/README.md" in body
    assert "| 0.0.2 | enforces |" in body
    assert "| 0.0.1 | advisory |" in body
    assert "friends before they run" in body, "a scannable summary, not the full text"
    assert "fails open" in body, "the caveat travels with the count"


def test_check_catches_a_stale_catalog_page(dist: Path) -> None:
    marketplace_main(["build", "--dist", str(dist)])
    assert marketplace_main(["build", "--dist", str(dist), "--check"]) == 0

    page = dist / CATALOG_PAGE
    page.write_text(page.read_text(encoding="utf-8").replace("2 policies", "99 policies"), encoding="utf-8")
    assert marketplace_main(["build", "--dist", str(dist), "--check"]) == 1


def test_readme_is_never_touched(dist: Path) -> None:
    """The repository's rules put README.md off limits to tooling; honour it in both modes."""
    readme = dist / "README.md"
    readme.write_bytes(b"# hand written" + bytes([10]))
    before = readme.stat()

    marketplace_main(["build", "--dist", str(dist)])
    after_build = readme.stat()
    assert (after_build.st_size, after_build.st_mtime_ns) == (before.st_size, before.st_mtime_ns)

    assert marketplace_main(["build", "--dist", str(dist), "--check"]) == 0
    after_check = readme.stat()
    assert (after_check.st_size, after_check.st_mtime_ns) == (before.st_size, before.st_mtime_ns)


def test_cursor_tree_gets_cursors_own_index_schema(dist: Path) -> None:
    """`--tree cursor` writes `.cursor-plugin/marketplace.json` in Cursor's schema."""
    assert marketplace_main(["build", "--dist", str(dist), "--name", "chock-cursor", "--tree", "cursor"]) == 0
    index = json.loads((dist / ".cursor-plugin" / "marketplace.json").read_text(encoding="utf-8"))

    assert index["name"] == "chock-cursor"
    assert index["owner"] == {"name": "open-coder-ai"}
    assert index["metadata"]["description"]
    assert "description" not in index, "cursor puts the description under metadata"
    for entry in index["plugins"]:
        assert set(entry) == {"name", "source", "description"}
        assert entry["source"].startswith("./cursor/")


def test_codex_tree_reuses_the_witnessed_legacy_index(dist: Path) -> None:
    """`--tree codex` writes the legacy Claude-shape index with codex sources."""
    assert marketplace_main(["build", "--dist", str(dist), "--name", "chock-codex", "--tree", "codex"]) == 0
    index = json.loads((dist / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))

    assert index["description"], "legacy shape keeps the top-level description"
    sources = [entry["source"] for entry in index["plugins"]]
    assert sources and all(s.startswith("./codex/") for s in sources)
    assert not (dist / ".github" / "plugin" / "marketplace.json").exists()


DEVIN_URL = "https://github.com/open-coder-ai/chock-devin-plugins"


def test_devin_tree_requires_url(dist: Path, capsys) -> None:
    assert marketplace_main(["build", "--dist", str(dist), "--tree", "devin"]) == 2
    assert "requires --url" in capsys.readouterr().err
    assert not (dist / ".devin-plugin" / "plugin.json").exists()


def test_devin_tree_writes_a_root_meta_plugin_not_an_index_file(dist: Path) -> None:
    """`--tree devin` writes a root `.devin-plugin/plugin.json` meta-plugin, no index file."""
    assert (
        marketplace_main(["build", "--dist", str(dist), "--name", "chock-devin", "--tree", "devin", "--url", DEVIN_URL])
        == 0
    )
    manifest = json.loads((dist / ".devin-plugin" / "plugin.json").read_text(encoding="utf-8"))

    assert manifest["name"] == "chock-devin"
    assert "enforces" not in manifest["description"] and "block" not in manifest["description"]
    assert manifest["optionalPlugins"], "at least one plugin from the built tree"
    for plugin in manifest["optionalPlugins"]:
        assert set(plugin) == {"source", "url", "path"}
        assert plugin["source"] == "git-subdir"
        assert plugin["url"] == DEVIN_URL
        assert plugin["path"].startswith("devin/")
    assert not (dist / ".claude-plugin" / "marketplace.json").exists()
    assert not (dist / ".cursor-plugin" / "marketplace.json").exists()


def test_devin_tree_check_catches_missing_stale_and_hand_edited(dist: Path, capsys) -> None:
    assert marketplace_main(["build", "--dist", str(dist), "--tree", "devin", "--url", DEVIN_URL, "--check"]) == 1
    assert "missing" in capsys.readouterr().out

    marketplace_main(["build", "--dist", str(dist), "--tree", "devin", "--url", DEVIN_URL])
    assert marketplace_main(["build", "--dist", str(dist), "--tree", "devin", "--url", DEVIN_URL, "--check"]) == 0

    (dist / ".devin-plugin" / "plugin.json").write_text("{}", encoding="utf-8")
    assert marketplace_main(["build", "--dist", str(dist), "--tree", "devin", "--url", DEVIN_URL, "--check"]) == 1
    assert "differs" in capsys.readouterr().out
