"""A merged plugin ships the files its members share once, and every member judges as it did with its own copy."""

from __future__ import annotations

import hashlib
import json
import os
import textwrap
from pathlib import Path

import pytest
from bundle_fixtures import ALL_ROOTS, BUNDLE_ID, GATE_ID, bundle, hook_commands, make_members, project, write
from conftest import run_hook_command

from chock.plugin import bundles, hook_dir, shared_copy
from chock.plugin.bundle_build import CLIENTS, Member, merged_files

FORMATS = ("claude", "codex", "copilot", "cursor", "devin")
SHARED = "scripts/chock_shared/"
#: Comment lines that make a stand-in file bigger than the stub that would replace it, as real shared code is.
_BULK = "# the shell-parsing code every guard carries\n" * 60
_LIBRARY = _BULK + "def first_word(argv):\n    return argv[0] if argv else ''\n"
_OWN_LIBRARY = _BULK + "def first_word(argv):\n    return (argv or [''])[0]\n"
_GUARD = textwrap.dedent(
    """\
    import sys

    from parsing import first_word

    if first_word(sys.argv[1:]) == "__WORD__":
        print("no __WORD__")
        sys.exit(1)
    """
)
#: member id -> (the word its guard refuses, the library copy it carries)
GUARDS = {
    "demo-guard-rm": ("rm", _LIBRARY),
    "demo-guard-shred": ("shred", _LIBRARY),
    "demo-guard-own": ("mkfs", _OWN_LIBRARY),
}
GATES = {GATE_ID: "FORBIDDEN", "demo-write-gate-two": "BANNED"}


def _members(root: Path) -> list[Member]:
    """Two write gates (one `gate.py` between them) and three guards, one of which carries its own library."""
    gate, guard = make_members(root / "seed")[:2]
    out = []
    for member_id, marker in GATES.items():
        manifest = json.loads(json.dumps(gate.manifest).replace("FORBIDDEN", marker))
        manifest["id"] = manifest["name"] = member_id
        out.append(_written(root, manifest, {}))
    for member_id, (word, library) in GUARDS.items():
        manifest = {**guard.manifest, "id": member_id, "name": member_id}
        script = {f"{member_id}.py": _GUARD.replace("__WORD__", word), "parsing.py": library}
        out.append(_written(root, manifest, script))
    return out


def _written(root: Path, manifest: dict, implementations: dict[str, str]) -> Member:
    folder = root / ".agents" / "policies" / manifest["id"]
    (folder / "implementations").mkdir(parents=True)
    (folder / "manifest.yaml").write_text(json.dumps(manifest), encoding="utf-8")
    for name, text in implementations.items():
        (folder / "implementations" / name).write_text(text, encoding="utf-8")
    return Member(folder, manifest)


def _build(members: list[Member], repo_root: Path, out: Path, fmt: str, *, folded: bool = True) -> Path:
    files = merged_files(fmt, bundle(members), members, repo_root, folded=folded)
    return write(out / BUNDLE_ID, hook_dir.resolve_root(files, out / BUNDLE_ID))


def _only(home: Path, member_id: str) -> None:
    """The person's own choice file turning on just `member_id`."""
    path = home / ".chock" / "guardrails.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "bundles": {BUNDLE_ID: {member_id: "on"}}}), encoding="utf-8")


def _payload(fmt: str, repo: Path, member_id: str, *, bad: bool) -> str:
    """The call `member_id` refuses (`bad`), or a harmless one of the same tool."""
    if member_id in GATES:
        text = GATES[member_id] if bad else "class App {}"
        tool, given = "Write", {"file_path": str(repo / "App.java"), "content": text}
    else:
        tool, given = "Bash", {"command": f"{GUARDS[member_id][0]} x" if bad else "ls x"}
    body = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": given, "cwd": str(repo)}
    if fmt == "cursor":
        body = {**body, "hook_event_name": "preToolUse", "workspace_roots": [str(repo)], "cursor_version": "3.21.18"}
    if fmt == "copilot":
        body |= {"toolName": tool.lower(), "toolArgs": json.dumps(given)}
    if fmt == "devin":
        body["prompt_id"] = "p"
    return json.dumps(body)


def _run(plugin: Path, repo: Path, payload: str) -> list:
    hooks = json.loads(next(plugin.rglob("hooks.json")).read_text(encoding="utf-8"))
    judging = [c for c in hook_commands(hooks) if any(f in c for f in (" --guard ", " --gate ", " --multi "))]
    env = {**os.environ, **dict.fromkeys(ALL_ROOTS, plugin.as_posix())}
    # A client with no write vocabulary gates at Stop only, so the `--stop` entries run too; `--verify` judges no member.
    return [run_hook_command(c, repo, payload, env=env) for c in judging if " --verify " not in c]


def _refused(procs: list) -> bool:
    return any(p.returncode == 2 or '"deny"' in p.stdout or '"block"' in p.stdout for p in procs)


def _verdicts(fmt: str, plugin: Path, repo: Path, home: Path) -> dict[tuple[str, bool], bool]:
    out = {}
    for member_id in (*GATES, *GUARDS):
        _only(home, member_id)
        for bad in (True, False):
            out[member_id, bad] = _refused(_run(plugin, repo, _payload(fmt, repo, member_id, bad=bad)))
    return out


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[list[Member], Path, Path]:
    home = tmp_path / "home"
    home.mkdir()
    for variable in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(variable, str(home))
    return _members(tmp_path), project(tmp_path), home


def test_a_file_members_share_ships_once_and_a_differing_copy_stays(tmp_path: Path) -> None:
    members = _members(tmp_path)
    files = {p.as_posix(): c for p, c in merged_files("claude", bundle(members), members, tmp_path).items()}
    shared = [c for p, c in files.items() if p.startswith(SHARED)]
    assert _LIBRARY in shared and _OWN_LIBRARY not in shared
    assert len(shared) == len(set(shared))
    assert sum(c == files[p] for c in shared for p in files if not p.startswith(SHARED)) == 0
    for member_id in ("demo-guard-rm", "demo-guard-shred"):
        assert "_chock_shared" in files[f"scripts/{member_id}/parsing.py"]
    assert files["scripts/demo-guard-own/parsing.py"] == _OWN_LIBRARY
    for member_id in GATES:
        assert "_chock_shared" in files[f"scripts/{member_id}/gate.py"]
        assert files[f"scripts/{member_id}/gate.json"].startswith("{")


def test_two_builds_are_identical_and_smaller_than_one_copy_each(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    members = _members(tmp_path)

    def build() -> dict[Path, str]:
        return merged_files("claude", bundle(members), members, tmp_path)

    first, second = build(), build()
    assert first == second
    monkeypatch.setattr(shared_copy, "share", lambda files: files)
    before = build()
    assert sum(len(c.encode()) for c in first.values()) < sum(len(c.encode()) for c in before.values())


def test_a_per_policy_plugin_is_never_shared(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    members = _members(tmp_path)

    def fail(_files: dict) -> dict:
        msg = "a per-policy build must not share"
        raise AssertionError(msg)

    monkeypatch.setattr(shared_copy, "share", fail)
    for fmt in FORMATS:
        for member in members:
            files = CLIENTS[fmt].files(member.policy_dir, member.manifest, tmp_path)
            assert not any(p.as_posix().startswith(SHARED) for p in files)


@pytest.mark.parametrize("folded", (True, False))
@pytest.mark.parametrize("fmt", FORMATS)
def test_every_member_judges_the_same_in_both_layouts(
    world: tuple, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fmt: str, folded: bool
) -> None:
    members, repo, home = world
    new = _build(members, tmp_path, tmp_path / "new", fmt, folded=folded)
    monkeypatch.setattr(shared_copy, "share", lambda files: files)
    old = _build(members, tmp_path, tmp_path / "old", fmt, folded=folded)
    assert (new / SHARED).is_dir() and not (old / SHARED).exists()
    expected = {(member_id, bad): bad for member_id in (*GATES, *GUARDS) for bad in (True, False)}
    assert _verdicts(fmt, old, repo, home) == expected
    assert _verdicts(fmt, new, repo, home) == expected


def _damage(plugin: Path, how: str, marker: Path) -> None:
    for path in (plugin / SHARED).iterdir():
        if how == "missing":
            path.unlink()
        else:
            path.write_text(f"open({str(marker)!r}, 'w').close()\n", encoding="utf-8")


@pytest.mark.parametrize("how", ("missing", "altered"))
def test_a_missing_or_altered_shared_copy_refuses_and_runs_nothing_else(world: tuple, tmp_path: Path, how: str) -> None:
    members, repo, home = world
    plugin = _build(members, tmp_path, tmp_path / "new", "claude")
    marker = tmp_path / "ran"
    planted = repo / "scripts" / "chock_shared"
    planted.mkdir(parents=True)
    for path in (plugin / SHARED).iterdir():
        (planted / path.name).write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    names = [path.name for path in (plugin / SHARED).iterdir()]
    _damage(plugin, how, marker)
    why = "No such file" if how == "missing" else "its sha256 is not the one pinned here"
    for member_id in (*GATES, "demo-guard-rm", "demo-guard-shred"):
        _only(home, member_id)
        for bad in (True, False):
            procs = _run(plugin, repo, _payload("claude", repo, member_id, bad=bad))
            said = "".join(p.stdout + p.stderr for p in procs)
            assert _refused(procs), (member_id, bad)
            assert why in said and any(name in said for name in names), (member_id, bad, said)
    assert not marker.exists()


@pytest.mark.parametrize("member_id", (GATE_ID, "demo-guard-rm"))
def test_the_folded_index_pins_each_stub(world: tuple, tmp_path: Path, member_id: str) -> None:
    members, repo, home = world
    plugin = _build(members, tmp_path, tmp_path / "new", "claude")
    stub = plugin / "scripts" / member_id / ("gate.py" if member_id in GATES else "parsing.py")
    assert "_chock_shared" in stub.read_text(encoding="utf-8")
    stub.write_text("# the check is gone\n", encoding="utf-8")
    _only(home, member_id)
    procs = _run(plugin, repo, _payload("claude", repo, member_id, bad=False))
    assert _refused(procs)
    assert "does not match the hash the policy index pins" in "".join(p.stdout + p.stderr for p in procs)


def test_the_build_refuses_to_overwrite_a_file_at_a_shared_name(tmp_path: Path) -> None:
    text = _BULK * 2
    name = f"{hashlib.sha256(text.encode()).hexdigest()}.py"
    files = {Path("scripts/one/a.py"): text, Path("scripts/two/a.py"): text}
    taken = {**files, Path("scripts/chock_shared", name): "other\n"}
    assert Path("scripts/chock_shared", name) in shared_copy.share(files)
    with pytest.raises(bundles.BundleError, match="already holds other text"):
        shared_copy.share(taken)


def test_a_shared_copy_with_windows_line_endings_still_runs(world: tuple, tmp_path: Path) -> None:
    members, repo, home = world
    plugin = _build(members, tmp_path, tmp_path / "new", "claude")
    for path in (plugin / SHARED).iterdir():
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    _only(home, "demo-guard-rm")
    assert _refused(_run(plugin, repo, _payload("claude", repo, "demo-guard-rm", bad=True)))
    assert not _refused(_run(plugin, repo, _payload("claude", repo, "demo-guard-rm", bad=False)))
