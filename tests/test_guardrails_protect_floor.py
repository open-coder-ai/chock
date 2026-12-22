"""main's refusals are the floor: an exception that lets a read through never lets a write through."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_guardrails_protect import GUARD, IMPL

sys.path.insert(0, str(IMPL))

FLOOR = [
    "sed -Ei 's/on/off/' .chock/guardrails.json",
    "sed -ri 's/on/off/' .chock/guardrails.json",
    "sed -ni 'p' .chock/guardrails.json",
    "sed -n 'w .chock/guardrails.json' a",
    "sed -n '1,5w .chock/guardrails.json' a",
    "find .chock -name '*.json' -exec sed -i s/on/off/ {} +",
    "echo .chock/guardrails.json | xargs sed -i s/on/off/",
    "echo .chock/guardrails.json | xargs truncate -s 0",
    "echo .chock/guardrails.json | xargs touch",
    "python3.11 -c \"open('.chock/guardrails.json','w')\"",
    "uv run python -c \"open('.chock/guardrails.json','w')\"",
    "bun -e \"require('fs').writeFileSync('.chock/guardrails.json','{}')\"",
    "[IO.File]::WriteAllText('.chock/guardrails.json', '{}')",
    "gh release download v1 -D .chock --clobber",
    'dd of="/home/a person/.chock/guardrails.json"',
    'wget -O "/home/a person/.chock/guardrails.json" http://example.invalid/x',
    'nano "/home/a person/.chock/guardrails.json"',
    'patch "/home/a person/.chock/guardrails.json" x.diff',
    "Move-Item -Destination x -Path .chock",
    "cp -r other/.chock .",
    "cp x -t '.chock'",
    "chock --repo . bundle off x",
    "chock -C dir bundle off x",
    "python -m chock --root . bundle on x",
    'cd "$D" && echo x > guardrails.json',
    "env -C .chock truncate -s 0 guardrails.json",
    "env -C .chock truncate -s 0 *.json",
    "if cd .chock; then echo x > guardrails.json; fi",
    'cd "$D" && rm -rf *',
    "cd ~/.chock && sed -i s/a/b/ *log.json",
    "git restore -s main -- '*.json'",
    "watch -n1 'cp x .chock/guardrails.json'",
    "rsync --remove-source-files .chock/ out/",
    "tar -cf out.tar --remove-files .chock",
    "cp -t .chock x",
    "cp x .chock",
    "rsync -a other/ .chock/",
    "tar -xf a.tar -C .chock",
    "bash -c 'cat a > .chock/guardrails.json'",
    "cat a > $(echo .chock/guardrails.json)",
    'for f in .chock/guardrails.json; do rm "$f"; done',
    "python3 -c \"import json; json.dump({}, open('.chock/guardrails.json','w'))\"",
    "cat <<EOF | sh\ncp x .chock/guardrails.json\nEOF",
]
ADDED = [
    "git mv .chock x",
    "echo 'chock bundle off x' | sh",
    "printf 'chock bundle off x' | bash",
    "$(which chock) bundle off x",
    "$(command -v chock) bundle off x",
    "alias c=chock; c bundle off x",
    "ls -a | xargs rm -rf",
    'for f in .*; do rm -rf "$f"; done',
    "rsync -a --delete /tmp/empty/ ./",
    "zip -rm out.zip .chock",
    "robocopy C:/empty . /MIR",
    "(Get-Item .chock).Delete($true)",
    "Get-ChildItem -Force | Remove-Item -Recurse",
]
#: Session notes and anything else under a state folder, their permissions, and a name the text cannot finish.
STATE_AND_PERMISSIONS = [
    "truncate -s 0 ~/.chock/state/*.seen",
    "rm ~/.chock/state/*.seen",
    "rm .chock/state/guardrails-session-on-b-s.seen",
    "mv ~/.chock/state/guardrails-session-on-b-s.seen /tmp/gone",
    "for f in ~/.chock/state/*.seen; do echo '[]' > \"$f\"; done",
    'for f in .chock/state/*; do truncate -s 0 "$f"; done',
    "echo '[]' > .chock/state/anything.seen",
    "cp empty .chock/state/other",
    "cd .chock/state && truncate -s 0 *.seen",
    'cd "$D" && truncate -s 0 *.seen',
    "python3 -c \"open('.chock/state/x.seen','w').write('[]')\"",
    "find ~/.chock/state -name '*.seen' -exec truncate -s 0 {} +",
    "chmod 000 ~/.chock/state",
    "chmod -R a-r ~/.chock",
    "chmod 000 .chock/state/x.seen",
    "chown nobody .chock",
    "chattr +i ~/.chock/state",
    "icacls .chock\\guardrails.json /deny Everyone:F",
    "a=g; echo x | tee ~/.chock/$a*",
    "echo x > ~/.chock/g$suffix",
    "cp x .chock/$(cat name)",
    "truncate -s 0 .chock/g*",
]
STATE_READS = [
    "cat ~/.chock/state/guardrails-session-on-b-s.seen",
    "ls -la ~/.chock/state",
    "grep -r on .chock/state",
    "head -n 1 .chock/state/*.seen",
    'for f in ~/.chock/state/*.seen; do cat "$f"; done',
    "cat .chock/$name",
    "chmod +x scripts/run.sh",
    "rm -f src/state/*.seen",
    "truncate -s 0 logs/*.log",
]
ORDINARY = [
    'cd "$REPO" && cat .chock/guardrails.json',
    "bash -c 'cat .chock/guardrails.json'",
    'echo "$(cat .chock/guardrails.json)"',
    'for f in .chock/guardrails.json; do cat "$f"; done',
    "python3 -c \"import json; print(json.load(open('.chock/guardrails.json')))\"",
    "git commit -m \"$(cat <<'EOF'\nExplain guardrails.json and chock bundle off\nEOF\n)\"",
    "cat <<'EOF' > docs/notes.md\nThe file .chock/guardrails.json switches members; rm -rf .chock removes them.\nEOF",
    "gh pr create --title x --body-file - <<'EOF'\nAbout .chock/guardrails.json\nEOF",
    "find . -type d -empty -delete",
    "sh -c 'cat .chock/guardrails.json'",
    "zsh -c 'cat .chock/guardrails.json'",
    "dash -c 'cat .chock/guardrails.json'",
    'powershell -c "Get-Content .chock/guardrails.json"',
    'echo "$(git log -1 -- .chock/guardrails.json)"',
    "bash -c 'gh pr view 1; cat .chock/guardrails.json'",
]
CAP_SECONDS = 1.0


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "home" / "repo"
    for folder in (".chock/state", "docs", "dir", "other/.chock"):
        (root / folder).mkdir(parents=True)
    (root / ".chock" / "guardrails.json").write_text("{}", encoding="utf-8")
    return root


def _run(command: str, repo: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "CHOCK_RAW_COMMAND": command, "HOME": str(repo.parent)}
    return subprocess.run(
        [sys.executable, "-B", str(GUARD)], cwd=repo, env=env, capture_output=True, text=True, check=False
    )


@pytest.mark.parametrize("command", FLOOR + ADDED + STATE_AND_PERMISSIONS)
def test_the_floor_and_the_additions_refuse(repo: Path, command: str) -> None:
    proc = _run(command, repo)
    assert proc.returncode == 1, (proc.stdout, proc.stderr)


@pytest.mark.parametrize("command", ORDINARY + STATE_READS)
def test_reading_and_prose_pass(repo: Path, command: str) -> None:
    proc = _run(command, repo)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)


@pytest.mark.parametrize(
    "command",
    ["cd a; " * 20000, "true; " * 34000, "cd a; " * 1999, "echo " + "x " * 24000],
    ids=["20000-cd", "200000-characters", "most-cd-judged", "longest-line-judged"],
)
def test_a_long_line_is_decided_in_time(repo: Path, command: str) -> None:
    from chock_guardrails_protect import refusal  # the guard's own folder, added to the path above

    started = time.monotonic()
    refusal(command, repo)
    assert time.monotonic() - started < CAP_SECONDS
