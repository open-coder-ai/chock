"""A catalog with several advice groups, long descriptions and three members with a warn gate."""

from __future__ import annotations

import shutil
from pathlib import Path

import yaml
from bundle_fixtures import GATE_ID, GUARD_ID, make_members

SCANNER_ID = "demo-scanner"
WARN_IDS = ("demo-warn-habit", "demo-warn-agentic", "demo-warn-act")
ADVICE_IDS = ("demo-habit", "demo-agentic", "demo-act")
LONG = ("Load this when " + "the work calls for the advice this group holds; " * 9).strip()
GROUPS = [
    {"name": "working-habits", "description": f"Habits. {LONG}", "ids": [ADVICE_IDS[0], WARN_IDS[0]]},
    {"name": "owasp-agentic", "description": f"OWASP agentic. {LONG}", "ids": [ADVICE_IDS[1], WARN_IDS[1]]},
    {"name": "eu-ai-act", "description": f"EU AI Act. {LONG}", "ids": [WARN_IDS[2], ADVICE_IDS[2]]},
]
_ORDER = [m for g in GROUPS for m in g["ids"]]


def _policy(root: Path, policy_id: str) -> None:
    pack = root / "base" / policy_id
    manifest = {
        "id": policy_id,
        "name": policy_id,
        "version": "0.0.1",
        "description": f"{policy_id} says what to do.",
        "artifact": "rule",
        "enforcement": "advise",
        "provenance": {"author": "t", "license": "Apache-2.0"},
        "lifecycle": {"status": "production" if policy_id in ADVICE_IDS else "draft"},
    }
    if policy_id in WARN_IDS:
        manifest["artifact"] = "hook"
        manifest["hook"] = {
            "gate": {
                "kind": "content_regex",
                "on": ["tool_use"],
                "action": "warn",
                "message": "think first",
                "params": {"content_pattern": "RISKY"},
            }
        }
    pack.mkdir(parents=True)
    (pack / "manifest.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    if policy_id == ADVICE_IDS[0]:
        (pack / "skill" / "references").mkdir(parents=True)
        (pack / "skill" / "references" / "more.md").write_text("Look twice.\n", encoding="utf-8")


def write_membership(repo: Path, groups: list | None = GROUPS) -> None:
    doc: dict = {
        "schema": 1,
        "chock": [{"id": GUARD_ID, "recommended": True}, {"id": GATE_ID, "recommended": False}],
        "chock-guidance": [{"id": i} for i in _ORDER],
        "chock-scanners": [{"id": SCANNER_ID}],
        "none": [],
    }
    if groups is not None:
        doc["guidance_groups"] = groups
    path = repo / "plugins" / "membership.yaml"
    path.parent.mkdir(exist_ok=True)
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")


def catalog(root: Path) -> Path:
    """Guards under `base/`, a scanner outside it and six advice policies, with their membership file."""
    for member in make_members(root / "authoring"):
        shutil.copytree(member.policy_dir, root / "base" / member.id)
    outside = root / "compliance" / SCANNER_ID
    shutil.copytree(root / "base" / GATE_ID, outside)
    manifest = yaml.safe_load((outside / "manifest.yaml").read_text(encoding="utf-8"))
    manifest |= {"id": SCANNER_ID, "name": SCANNER_ID, "lifecycle": {"status": "production"}}
    (outside / "manifest.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    for policy_id in _ORDER:
        _policy(root, policy_id)
    entries = [{"id": SCANNER_ID, "path": f"compliance/{SCANNER_ID}"}]
    (root / "registry.yaml").write_text(yaml.safe_dump({"policies": entries}), encoding="utf-8")
    write_membership(root)
    return root
