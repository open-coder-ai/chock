"""The built-in self-protection against a deleted state folder, a one-shot runner and a name put together."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_guardrails_protect import _guard

STATE_DELETES = [
    "rm -rf ~/.chock/state",
    "rm -rf .chock/state",
    "rm -r ~/.chock/state/",
    'rm -fr "$HOME/.chock/state"',
    "rm --recursive --force ~/.CHOCK/State",
    "rm -rf ~/.chock",
    "rm -rf .chock",
    "rm -rf ~/.chock/state/*",
    "rm -rf ~/.chock/st*",
    "rm -rf ~/.chock/*",
    "rm -rf ~/.chock/{state,log}",
    "cd ~/.chock && rm -rf state",
    "cd ~/.chock && rm -rf *",
    "rmdir .chock/state",
    "find ~/.chock/state -delete",
    "find ~/.chock -type f -exec rm {} +",
    "mv ~/.chock/state /tmp/gone",
    "sudo rm -rf ~/.chock/state",
    "bash -c 'rm -rf ~/.chock/state'",
    "echo ~/.chock/state | xargs rm -rf",
    "python3 -c \"import shutil,os; shutil.rmtree(os.path.expanduser('~/.chock/state'))\"",
    "Remove-Item -Recurse -Force $HOME\\.chock\\state",
    "timeout 5 rm -rf ~/.chock/state",
    "rm -rf ~/.chock/",
    "rm -rf .chock/",
    "find ~/.chock -delete",
    "find .chock -delete",
    "Remove-Item -Recurse -Force $HOME\\.chock",
    "Remove-Item -Recurse .chock",
]
RUNNERS = [
    "uvx chock@1.4.0 bundle off x",
    "uvx chock==1.4.0 bundle on x",
    "uvx chock@latest bundle status --adopt",
    "uvx.exe chock@1.4.0 bundle off x",
    "uvx 'chock[all]>=1.4' bundle off x",
    "uvx --from chock==1.4.0 chock bundle off x",
    "uvx --from chock chock bundle status --adopt",
    "pipx run chock bundle off x",
    "pipx run chock==1.4.0 bundle off x",
    "pipx run --spec chock==1.4.0 chock bundle on x",
    "uv tool run chock@1.4.0 bundle off x",
    "uv tool run --from chock==1.4.0 chock bundle on x",
    "python -m chock bundle status --adopt",
    "python3 -I -m chock.cli bundle off x",
    "python3 -mchock bundle off x",
    "bash -c 'uvx chock@1.4.0 bundle off x'",
]
ASSEMBLED = [
    "python3 -c \"import os; open(os.path.expanduser('~/.chock/guard'+'rails.json'),'w').write('{}')\"",
    "python3 -c \"open('.chock/guard' + 'rails.json','w').write('{}')\"",
    "python3 -c \"p=''.join(['.chock/guard','rails.json']); open(p,'w')\"",
    "node -e \"require('fs').writeFileSync('.chock/guard'+'rails.json','{}')\"",
    "a=gu; b=ardra; c=ils.json; echo x > .chock/$a$b$c",
    "a=gu; b=${a}ardra; echo x > .chock/${b}ils.json",
    "d=.ch; e=ock; rm -rf ~/$d$e/state",
    "c=chock; uvx $c@1.4.0 bundle off x",
    "python3 -c \"import shutil; shutil.rmtree('.chock/'+'state')\"",
    "python3 - <<'EOF'\nopen('.chock/guard'+'rails.json','w').write('{}')\nEOF",
]
READS = [
    "cat .chock/guardrails.json",
    "cat .chock/guard'rails'.json",
    "cat ~/.chock/state/guardrails.sha256",
    "chock bundle status",
    "uvx chock@1.4.0 bundle status",
    "uvx --from chock==1.4.0 chock bundle status",
    "pipx run chock bundle status",
    "uv tool run chock@1.4.0 bundle status",
    "python -m chock bundle status",
    "uvx chock@1.4.0 check",
    "uvx ruff check src/chock",
    "pip install chock==1.4.0",
    "ls -la ~/.chock/state",
    "du -sh .chock/state",
    "rm -rf build",
    "rm -rf ./dist",
    "rm -f build/*.o",
    "rm .chock/log/old.log",
    "rm -rf src/state",
    "rm -rf node_modules/.cache/state",
    "rm -rf chock-dist",
    "cd build && rm -rf state",
    "find . -name '*.pyc' -delete",
    "find .chock -name '*.log'",
    "python3 -c \"import shutil; shutil.rmtree('build')\"",
    "python3 -c \"print('guard' + 'rails')\"",
    "d=build; rm -rf $d/state",
    "git log --oneline -- src/chock/guardrails",
]


@pytest.mark.parametrize("command", STATE_DELETES + RUNNERS + ASSEMBLED)
def test_the_shell_guard_refuses(tmp_path: Path, command: str) -> None:
    proc = _guard(command, tmp_path)
    assert proc.returncode == 1, (proc.stdout, proc.stderr)
    assert "may not change .chock/guardrails.json" in proc.stdout


@pytest.mark.parametrize("command", READS)
def test_the_shell_guard_allows(tmp_path: Path, command: str) -> None:
    proc = _guard(command, tmp_path)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)
