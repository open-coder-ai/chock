"""The refusals an agent reads."""

REFUSED = (
    "chock: an agent may not change .chock/guardrails.json or ~/.chock/guardrails.json (or their .chock/state "
    "record or session binding), the files that switch "
    "this bundle's guardrails on and off, nor run `chock bundle on|off` or `--adopt`, nor delete, move or rewrite a "
    "`.chock` folder or this plugin's files. Reading is fine; a plain read on its own line passes. Show the person "
    "the exact `chock bundle on|off <policy-id>` command to run in their own shell, and wait."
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
