"""What an agent is told when the guard refuses (stdlib only)."""

from __future__ import annotations

REFUSED = (
    "chock: an agent may not change .chock/guardrails.json or ~/.chock/guardrails.json (or their .chock/state "
    "record or session binding), the files that switch "
    "this bundle's guardrails on and off, nor delete or move a `.chock` or `.chock/state` folder, nor run "
    "`chock bundle on|off` or `--adopt`, nor change or run anything in this plugin's own installed folder. "
    "Reading is fine. To clean or stash untracked files, leave the folder "
    "out (`git clean -fd -e .chock`) or name the paths you mean. To switch a policy, show the person "
    "the exact `chock bundle on|off <policy-id>` command to run in their own shell, and wait."
)

TOO_LONG = (
    " This line is too long to check within the hook's time (over 50,000 characters or 2,000 commands), so it is "
    "refused unread: split it, or write long text with a file tool."
)

INSTALL_REFUSED = (
    "chock: an agent may not accept custom policy code for a person: no `chock install --trust-local` and no write "
    "to an install marker (chock.selection.json). Reading is fine. Show the person the exact "
    "`chock install --selection <file> --trust-local <id>=<sha256>` command to run in their own shell after they "
    "read the code, or let them run `chock install` in a terminal and answer its question; then wait."
)

LOG_REFUSED = (
    "chock: an agent may not change .chock/chock-log.json or ~/.chock/chock-log.json, the files that set how much "
    "chock logs (level, max_bytes), whether to raise or lower it. Reading is fine. Show the person the exact JSON "
    "to put in the file from their own editor or shell, and wait."
)
