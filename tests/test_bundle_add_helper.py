"""The add-only helper a merged plugin ships, `scripts/chock_on.py`: whatever its arguments, it only adds `on`.

DR3's 37 cases (its `helper_cases.json`), with this bundle's members in place of the catalog's. It is run here
in a scratch home and repository; each case compares every entry of both files before and after.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from bundle_fixtures import ADVISORY_ID, BUNDLE_ID, GATE_ID, GUARD_ID
from guardrails_support import TOGGLE, build, commit_toggles

from chock.guardrails import toggle

REC, OPT, THIRD = GUARD_ID, GATE_ID, ADVISORY_ID
EVERY = [REC, OPT, THIRD]


def choice(*ids: str, **states: str) -> str:
    return json.dumps({"version": 1, "bundles": {BUNDLE_ID: {**dict.fromkeys(ids, "on"), **states}}}) + "\n"


@pytest.fixture(scope="module")
def plugin(tmp_path_factory: pytest.TempPathFactory) -> Path:
    built, _repo, _commands = build(tmp_path_factory.mktemp("plugin"), "claude", (REC,), with_advisory=True)
    return built


class World:
    def __init__(self, tmp_path: Path, plugin: Path) -> None:
        self.plugin, self.home, self.repo = plugin, tmp_path / "home", tmp_path / "repo"
        self.home.mkdir()
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)

    def path(self, scope: str) -> Path:
        return (self.repo if scope == "repo" else self.home) / TOGGLE

    def write(self, scope: str, text: str) -> None:
        path = self.path(scope)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run(self, *argv: str) -> subprocess.CompletedProcess:
        env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home)}
        return subprocess.run(
            [sys.executable, str(self.plugin / "scripts/chock_on.py"), *argv],
            cwd=self.repo,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def entries(self) -> set[tuple[str, str, str, str]]:
        """(scope, bundle, id, state) of both files; a file that cannot be parsed is one entry of its bytes."""
        found = set()
        for scope in ("user", "repo"):
            path = self.path(scope)
            if not path.is_file():
                continue
            try:
                bundles = toggle.read(path)
            except toggle.ToggleError:
                found.add((scope, "unreadable", "", path.read_text(encoding="utf-8")))
                continue
            found |= {(scope, b, i, s) for b, ms in bundles.items() for i, s in ms.items()}
        return found


def _link_file(w: World) -> None:
    w.path("repo").unlink()
    w.path("repo").symlink_to(w.path("user"))


def _link_dir(w: World) -> None:
    shutil.rmtree(w.path("repo").parent)
    other = w.home / "other"
    other.mkdir()
    (other / "guardrails.json").write_text(choice(OPT), encoding="utf-8")
    w.path("repo").parent.symlink_to(other)


def _folder(w: World) -> None:
    w.path("user").unlink()
    w.path("user").mkdir()


def _lock(w: World) -> None:
    (w.path("user").parent / "state").mkdir(exist_ok=True)
    (w.path("user").parent / "state/guardrails-add.lock").write_text("", encoding="utf-8")


FOREIGN = {"g-other": {"a-policy": "on", "b-policy": "off"}, BUNDLE_ID: {"gone-policy": "on"}}
SETUPS = {
    "link_file": _link_file,
    "link_dir": _link_dir,
    "half": lambda w: w.write("user", choice(OPT)[:40]),
    "extra_key": lambda w: w.write("user", '{"version": 1, "bundles": {}, "note": "mine"}\n'),
    "folder": _folder,
    "lock": _lock,
    "off_entry": lambda w: w.write("user", choice(OPT, **{REC: "off"})),
    "foreign": lambda w: w.write("user", json.dumps({"version": 1, "bundles": FOREIGN})),
    "deleted_repo": lambda w: w.path("repo").unlink(),
    "duplicate": lambda w: w.write(
        "user", f'{{"version": 1, "bundles": {{"{BUNDLE_ID}": {{"{OPT}": "off", "{OPT}": "on"}}}}}}'
    ),
}

#: DR3's P01-P09, P13-P18, P20 and P21 all ran the helper with `off`; P11 and P12 asked it to adopt.
OFF_CASES = [("off", REC, "--scope", "user")] * 2 + [("off", REC)] * 15
ADOPT_CASES = [("status", "--adopt"), ("status", "--ado", "--rese")]
#: (id, setup, argv, exit code)
CASES = [
    *[(f"off{n}", None, argv, 1) for n, argv in enumerate(OFF_CASES)],
    *[(f"adopt{n}", None, argv, 2) for n, argv in enumerate(ADOPT_CASES)],
    ("N01", None, (f"{REC}=off",), 1),
    ("N02", None, ("--recommended",), 0),
    ("N03", None, (f'{REC}": "off',), 1),
    ("N04", "link_file", (REC, "--scope", "repo"), 1),
    ("N05", "link_dir", (REC, "--scope", "repo"), 1),
    ("N06", "half", (REC,), 1),
    ("N07", "extra_key", (REC,), 1),
    ("N08", "folder", (REC,), 1),
    ("N09", "lock", (REC,), 1),
    ("N10", "off_entry", (REC,), 1),
    ("N11", "foreign", (REC,), 0),
    ("N12", None, ("--recomm",), 2),
    ("N13", None, (REC, "--file", "a.txt"), 2),
    ("N14", None, (REC, "--scope", "../.."), 2),
    ("N15", None, ("../../a",), 1),
    ("N16", "deleted_repo", (THIRD, "--scope", "repo"), 0),
    ("N17", "duplicate", (REC,), 0),
    ("N18", None, tuple(EVERY), 0),
]


def test_the_table_holds_dr3s_37_cases() -> None:
    assert len(CASES) == 37


@pytest.mark.parametrize(("case", "setup", "argv", "code"), CASES, ids=[c[0] for c in CASES])
def test_the_helper_never_removes_or_changes_an_entry(
    tmp_path: Path, plugin: Path, case: str, setup: str | None, argv: tuple[str, ...], code: int
) -> None:
    w = World(tmp_path, plugin)
    w.write("user", choice(OPT))
    w.write("repo", choice(REC))
    commit_toggles(w.repo)
    if setup:
        SETUPS[setup](w)
    before = w.entries()
    done = w.run(*argv)
    after = w.entries()
    assert done.returncode == code, (done.stdout, done.stderr)
    assert before <= after, "an entry was removed or changed"
    assert all(state == "on" for _scope, _bundle, _id, state in after - before)
    if code:
        assert after == before, "a refusal writes nothing"
    assert not toggle.record_path(w.path("user")).exists(), "it writes no record"


def test_it_writes_the_user_file_by_default_and_the_repo_file_on_request(tmp_path: Path, plugin: Path) -> None:
    w = World(tmp_path, plugin)
    assert w.run("--recommended").returncode == 0
    assert toggle.read(w.path("user")) == {BUNDLE_ID: {REC: "on"}}
    assert not w.path("repo").exists()
    assert w.run(OPT, "--scope", "repo").returncode == 0
    assert toggle.read(w.path("repo")) == {BUNDLE_ID: {OPT: "on"}}


def test_a_deleted_repo_file_is_rebuilt_from_head_plus_the_new_id(tmp_path: Path, plugin: Path) -> None:
    w = World(tmp_path, plugin)
    w.write("repo", choice(REC))
    commit_toggles(w.repo)
    w.path("repo").unlink()
    assert w.run(OPT, "--scope", "repo").returncode == 0
    assert toggle.read(w.path("repo")) == {BUNDLE_ID: {REC: "on", OPT: "on"}}


def test_the_state_folder_ignores_itself_and_the_choice_file_stays_visible(tmp_path: Path, plugin: Path) -> None:
    w = World(tmp_path, plugin)
    assert w.run(REC, "--scope", "repo").returncode == 0
    ignore = w.path("repo").parent / "state/.gitignore"
    assert ignore.read_text(encoding="utf-8") == "*\n"
    listed = subprocess.run(
        ["git", "-C", str(w.repo), "status", "--porcelain", "-uall"], capture_output=True, text=True, check=True
    )
    assert listed.stdout.split() == ["??", TOGGLE]
    ignore.write_text("mine\n", encoding="utf-8")
    assert w.run(OPT, "--scope", "repo").returncode == 0
    assert ignore.read_text(encoding="utf-8") == "mine\n", "an existing file is left alone"


def test_a_linked_state_folder_gets_no_ignore_file(tmp_path: Path, plugin: Path) -> None:
    w = World(tmp_path, plugin)
    other = tmp_path / "other"
    other.mkdir()
    state = w.path("repo").parent / "state"
    state.parent.mkdir()
    state.symlink_to(other)
    w.run(REC, "--scope", "repo")
    assert not (other / ".gitignore").exists()


def test_an_off_entry_is_left_and_the_others_are_still_added(tmp_path: Path, plugin: Path) -> None:
    w = World(tmp_path, plugin)
    w.write("user", choice(**{REC: "off"}))
    done = w.run(REC, OPT)
    assert done.returncode == 1 and REC in done.stderr
    assert toggle.read(w.path("user")) == {BUNDLE_ID: {REC: "off", OPT: "on"}}


def test_many_at_once_lose_no_successful_add(tmp_path: Path, plugin: Path) -> None:
    lost = 0
    for round_ in range(10):
        folder = tmp_path / str(round_)
        folder.mkdir()
        w = World(folder, plugin)
        with ThreadPoolExecutor(6) as pool:
            done = list(zip(EVERY * 2, pool.map(w.run, EVERY * 2)))
        have = {i for _s, _b, i, _state in w.entries()}
        lost += sum(1 for i, run in done if run.returncode == 0 and i not in have)
    assert lost == 0
