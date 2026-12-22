"""One copy of the Python files a merged plugin's members carry byte for byte; each member keeps a pinned stub."""

from __future__ import annotations

import hashlib
from pathlib import Path

from chock.plugin import bundles, hook_dir

#: Where the one copy of each shared file sits, inside the plugin's scripts.
SHARED_DIR = "chock_shared"
_STUB = Path(__file__).resolve().parent / "data" / "shared-stub.py.tmpl"
#: `scripts/<member>/<file>`: the shallowest path a member owns; anything above it is already there once.
_MEMBER_DEPTH = 3


def _stub(template: str, rel: Path, digest: str) -> str:
    up = str(len(rel.parts) - 2)
    return template.replace("__UP__", up).replace("__FOLDER__", SHARED_DIR).replace("__DIGEST__", digest)


def share(files: dict[Path, str]) -> dict[Path, str]:
    """`files` with each member-owned `.py` text that several members hold moved to one copy, where that saves bytes."""
    template = _STUB.read_text(encoding="utf-8")
    owners: dict[str, list[Path]] = {}
    for rel, content in files.items():
        member_code = rel.parts[0] == "scripts" and len(rel.parts) >= _MEMBER_DEPTH and rel.suffix == ".py"
        # text the folder's path is written into after the build (hook_dir.resolve_root) has no fixed hash
        if member_code and hook_dir.ROOT_TOKEN not in content:
            owners.setdefault(content, []).append(rel)
    out = dict(files)
    for content, held in owners.items():
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        stubs = {rel: _stub(template, rel, digest) for rel in held}
        size = len(content.encode("utf-8"))
        if size + sum(len(s.encode("utf-8")) for s in stubs.values()) < size * len(held):
            out.update(stubs)
            _put(out, Path("scripts", SHARED_DIR, f"{digest}.py"), content)
    return out


def _put(files: dict[Path, str], rel: Path, content: str) -> None:
    """Write a shared file, refused (never overwritten) where the name already holds other text."""
    if files.get(rel, content) != content:
        msg = f"{rel.as_posix()} already holds other text than the shared file of that hash"
        raise bundles.BundleError(msg)
    files[rel] = content
