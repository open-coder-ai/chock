"""`chock plugin build` output, pinned byte for byte for a catalog of published policy ids.

The per-policy golden was recorded from the build before the deprecation notice existed. Engine runtime copies are
left out, as in the single-half golden. Record again, on purpose, with CHOCK_REGEN_GOLDENS=1.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from guard_gate_support import GATE, GUARD, golden_of

from chock.plugin.cli import main as plugin_main

GOLDEN = Path(__file__).parent / "fixtures" / "plugin_build_golden.json"
CLIENT_FORMATS = ("claude", "codex", "copilot", "cursor", "devin")
MERGED = ("chock", "chock-guidance", "chock-scanners")
#: id -> (guard script suffix, carries a gate). Real ids: the deprecation notice marked published ids only.
POLICIES = {
    "agent-discipline": ("", False),
    "block-destructive-commands": ("sh", False),
    "block-pip-system-override": ("", True),
    "ci-github-actions-security": ("", True),
    "protect-agent-config": ("py", True),
    "scan-secrets": ("", True),
    "acme-own-policy": ("", False),
}
MEMBERSHIP = {
    "schema": 1,
    "chock": [{"id": "protect-agent-config", "recommended": True}, {"id": "scan-secrets", "recommended": False}],
    "chock-guidance": [{"id": "agent-discipline"}],
    "chock-scanners": [{"id": "ci-github-actions-security"}],
    "none": [],
}


def _manifest(policy_id: str, *, guarded: bool, gated: bool) -> dict[str, Any]:
    enforces = guarded or gated
    data: dict[str, Any] = {
        "id": policy_id,
        "name": policy_id,
        "version": "0.0.8",
        "description": f"{policy_id} stands in for a catalog policy.",
        "artifact": "hook" if enforces else "rule",
        "enforcement": "block" if enforces else "advise",
        "provenance": {"author": "t", "license": "Apache-2.0"},
        "lifecycle": {"status": "production" if gated else "draft"},
    }
    if gated:
        data["hook"] = {"gate": GATE}
    return data


def make_catalog(root: Path, *, membership: bool) -> Path:
    """The fixture catalog under `root/base/`, with `plugins/membership.yaml` when `membership`."""
    for policy_id, (suffix, gated) in POLICIES.items():
        pack = root / "base" / policy_id
        (pack / "implementations").mkdir(parents=True)
        data = _manifest(policy_id, guarded=bool(suffix), gated=gated)
        (pack / "manifest.yaml").write_text(yaml.safe_dump(data), encoding="utf-8", newline="\n")
        if suffix:
            body = GUARD if suffix == "py" else "#!/usr/bin/env bash\nexit 0\n"
            (pack / "implementations" / f"{policy_id}.{suffix}").write_text(body, encoding="utf-8", newline="\n")
    if membership:
        path = root / "plugins" / "membership.yaml"
        path.parent.mkdir()
        path.write_text(yaml.safe_dump(MEMBERSHIP, sort_keys=False), encoding="utf-8", newline="\n")
    return root


def build(repo: Path, fmt: str, dist: Path) -> dict[Path, str]:
    """{path under <dist>/<fmt>: text} of everything one `chock plugin build` wrote for `fmt`."""
    args = ["build", "--repo", str(repo), "--policies-dir", "base", "--format", fmt, "--out-dir", str(dist)]
    assert plugin_main(args) == 0
    tree = dist / fmt
    return {p.relative_to(tree): p.read_bytes().decode("utf-8") for p in sorted(tree.rglob("*")) if p.is_file()}


def _digests(files: dict[Path, str]) -> dict[str, str]:
    """{plugin folder: one digest over the path and bytes of each file in it, engine copies left out}."""
    folders: dict[str, list[tuple[str, str]]] = {}
    for path, digest in golden_of(files).items():
        folders.setdefault(path.split("/")[0], []).append((path, digest))
    return {name: hashlib.sha256(json.dumps(held).encode("utf-8")).hexdigest() for name, held in folders.items()}


def _check(section: str, built: dict[str, str]) -> None:
    golden = json.loads(GOLDEN.read_text(encoding="utf-8")) if GOLDEN.exists() else {}
    if os.environ.get("CHOCK_REGEN_GOLDENS") == "1":
        golden[section] = built
        GOLDEN.write_text(json.dumps(golden, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        pytest.skip(f"golden {section} recorded; commit the diff")
    frozen = golden[section]
    differing = sorted(path for path in built.keys() | frozen.keys() if built.get(path) != frozen.get(path))
    assert not differing, f"{section}: these built plugins differ from the golden: {differing}"


@pytest.mark.parametrize("fmt", ("agent-plugins", *CLIENT_FORMATS))
def test_per_policy_plugins_are_built_byte_for_byte_as_recorded(tmp_path: Path, fmt: str) -> None:
    files = build(make_catalog(tmp_path / "catalog", membership=False), fmt, tmp_path / "dist")
    _check(f"per-policy/{fmt}", _digests(files))


@pytest.mark.parametrize("fmt", CLIENT_FORMATS)
def test_merged_plugins_are_built_byte_for_byte_as_recorded(tmp_path: Path, fmt: str) -> None:
    files = build(make_catalog(tmp_path / "catalog", membership=True), fmt, tmp_path / "dist")
    merged = {rel: text for rel, text in files.items() if rel.parts[0] in MERGED}
    assert {rel.parts[0] for rel in merged} == set(MERGED)
    # The version carries a hash over every file, engine copies included.
    pinned = {rel: re.sub(r'("version": "[^"+]+\+)[0-9a-f]{12}"', r'\1HASH"', text) for rel, text in merged.items()}
    _check(f"merged/{fmt}", _digests(pinned))
