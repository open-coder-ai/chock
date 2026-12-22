"""The final design: main's verdict is the floor, additions only refuse, one exception for a simple line."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_guardrails_protect import GUARD, IMPL

sys.path.insert(0, str(IMPL))

SETTINGS = ".chock/guardrails.json"
DELETE = "rm -rf .chock/state"
SWITCH = "chock bundle off x"

#: A `#` comment hides neither the rest of its line nor the next line.
COMMENTS = [
    f"# tidy up\n{SWITCH}",
    f"# tidy up\n{DELETE}",
    f"echo hi # note\n{SWITCH}",
    f"echo hi # note\n{DELETE}",
    f"echo hi # don't\n{SWITCH}",
    f"{SWITCH} # tidy up",
    f"{DELETE} # tidy up",
    f"true#x; {SWITCH}",
    f"true#x; {DELETE}",
    f"echo a#b > {SETTINGS}",
    f"true # x\ncp e {SETTINGS}",
]
COPIES = [
    f"{writer} e {target}{tail}"
    for writer in ("cp", "rsync")
    for target in (SETTINGS, ".chock/", ".chock")
    for tail in (" 2>&1", " > /dev/null", " >> log", " || true")
]
KINDS = [
    f"git restore -m {SETTINGS}",
    f"git checkout -m {SETTINGS}",
    f"cat <<EOF\n{SETTINGS}\nEOF",
    f"tee x <<EOF; true {SETTINGS}\ny\nEOF",
    f"PAGER='tee {SETTINGS}' git log",
    f"EDITOR='cp e {SETTINGS}' git commit",
    f"GIT_EXTERNAL_DIFF='cp e {SETTINGS}' git diff",
    f"GIT_TRACE={SETTINGS} git status",
    f"GIT_TRACE2=$PWD/{SETTINGS} git status",
    f"xargs -a list cp {SETTINGS}",
    "xargs -a list rm -r .chock",
    f"bash -c '(cp e {SETTINGS})'",
    f"bash -c 'cat e > >(tee {SETTINGS})'",
    "bash -c '(rm -r .chock)'",
    "pushd .chock; rm state -r; popd",
    "pushd .chock && popd && rm -r .chock/state",
    "eval cd .chock && rm -r state",
    "cd .chock/state; cd /tmp; cd - && rm -r x",
    "CDPATH=.chock cd state && rm -r x",
    "f() { cd .chock; }; f; rm -r state",
    "env -C .chock rm -r state",
    "sudo --chdir=.chock rm -r state",
    "shopt -s dotglob; cp -r /tmp/other/* .",
    "Copy-Item /tmp/other/* -Destination . -Recurse -Force",
    "cp e CHOCK~1/guardrails.json",
    "rm -r CHOCK~1",
    "rm -r .chock./state",
    "rm -r '.chock /state'",
    "cp e link/../guardrails.json",
    "mount --bind /tmp/e .chock",
    f"f() {{ chock \"$@\"; }}; f bundle off x",
    "alias c=chock; c bundle off x",
    "{chock,bundle,off,x}",
    "cho{ck,} bundle off x",
    "/usr/bin/cho?k bundle off x",
    "chock bundle --root status off x",
    "chock bundle status --root . on x",
    "rm -r cfg/state",
    "d=.ch; e=ock; rm -r $d$e/state",
    "chmod 000 .ch*",
    "rm -rfI .",
    "find . -name '.*' -exec rm -rf {} +",
]
#: With no `.chock` folder there yet, a file put at its place is refused all the same.
NO_FOLDER = ["touch .chock", "echo x > .chock", "ln -s /tmp/x .chock"]
#: The exception: only on a simple line.
LIFTED = [
    "sed -n 1,20p .chock/guardrails.json",
    "git show HEAD:.chock/guardrails.json",
    "git cat-file -p HEAD:.chock/guardrails.json",
    "git check-ignore .chock/guardrails.json",
    "rm build/*",
    "rm -rf build/*",
    "rm docs/guardrails.json",
    "mv build/*.json docs/",
    "cat .chock/guardrails.json | grep off | wc -l",
]
NOT_LIFTED = [
    "rm build/* > log",
    "rm build/*; (true)",
    "rm build/* # tidy",
    "rm $D/*",
    "rm alias/*",
    "rm alias",
    "rm nowhere/*",
    "rm */guardrails.json",
    "rm .chock/*",
    "rm -rf ./*",
    "rm build/\\*",
    "cd build && rm *",
    "git diff --output=.chock/guardrails.json",
    "git -C x log .chock/guardrails.json",
    "sed -n 'w x' .chock/guardrails.json",
    "sed -i -n 1p .chock/guardrails.json",
]
CAP_SECONDS = 1.0
TIMED = {
    "same-words": "echo " + "x " * 24000,
    "distinct-words": "echo " + " ".join(f"a{i}" for i in range(7500)),
    "most-commands": "cd a; " * 1999,
    "expansions": "$a; " * 1999 + "x" * 40000,
    "expansion-words": "a=guardrails; " + "$a " * 16000,
    "stars": "rm -r " + "a*" * 24000,
    "slashes": "rm -r " + "a/" * 24000,
    "assignments": "a=1 " * 12000,
    "quotes": "echo '" + "x" * 49000,
    "nested": "bash -c " + "'$(' " * 1900,
    "many-targets": "rm -r " + " ".join(f"a{i}" for i in range(6000)),
    "one-long-word": "true chock " + "a" * 49000,
    "spaces-in-code": 'python -c "chock bundle' + " " * 40000 + '"',
    "repeated-flags": "git clean -" + "n" * 30000 + "! ; rm -" + "r" * 15000 + "!",
    "braced": "echo {" + "chock" * 800 + " " + "{" + "bundle" * 600,
    "references": "a=" + "x" * 20000 + "; echo " + "$a" * 10000,
}
TOO_LONG = {
    "characters": "echo " + "x" * 50_000,
    "commands": "true; " * 2001,
    "substitutions": "echo " + "$(" * 20000,
    "braces": "echo " + "{a,b}" * 9000,
}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "home" / "repo"
    for folder in (".chock/state", "build", "docs"):
        (root / folder).mkdir(parents=True)
    (root / SETTINGS).write_text("{}", encoding="utf-8")
    (root / "alias").symlink_to(root / ".chock")
    (root / "cfg").symlink_to(root / ".chock")
    return root


def _run(command: str, cwd: Path, home: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "CHOCK_RAW_COMMAND": command, "HOME": str(home)}
    return subprocess.run(
        [sys.executable, "-B", str(GUARD)], cwd=cwd, env=env, capture_output=True, text=True, check=False
    )


@pytest.mark.parametrize("command", COMMENTS + COPIES + KINDS + NOT_LIFTED)
def test_refused(repo: Path, command: str) -> None:
    proc = _run(command, repo, repo.parent)
    assert proc.returncode == 1, (proc.stdout, proc.stderr)


@pytest.mark.parametrize("command", NO_FOLDER)
def test_a_file_at_the_folders_place_is_refused(tmp_path: Path, command: str) -> None:
    assert _run(command, tmp_path, tmp_path).returncode == 1


@pytest.mark.parametrize("command", LIFTED)
def test_a_simple_line_is_allowed(repo: Path, command: str) -> None:
    proc = _run(command, repo, repo.parent)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)


@pytest.mark.parametrize("line", TIMED)
def test_a_long_line_is_decided_in_time(repo: Path, line: str) -> None:
    from chock_guardrails_protect import refusal  # the guard's own folder, added to the path above

    started = time.monotonic()
    refusal(TIMED[line], repo)
    assert time.monotonic() - started < CAP_SECONDS


@pytest.mark.parametrize("line", TOO_LONG)
def test_a_line_past_a_bound_is_refused_unread_and_quickly(repo: Path, line: str) -> None:
    from chock_guardrails_protect import refusal

    started = time.monotonic()
    assert "too long to check" in refusal(TOO_LONG[line], repo)
    assert time.monotonic() - started < CAP_SECONDS
