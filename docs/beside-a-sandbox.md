# Chock beside a sandbox

A container or sandbox and Chock answer different questions. This page says which, and what a block and an ask did in each Claude Code permission mode. Each line names its basis: a test, or the witness record. A line nothing measured says `unmeasured`.

Witness record: org-plan `witness/permission-modes/2026-11-20-claude-code-block-and-ask.md`. The owner ran it by hand on Windows, one session per mode, in a scratch repository with `block-no-verify` (block) and `protect-ci-workflows` (ask).

## What a container or sandbox stops

| Line | Basis |
|---|---|
| What a process can reach outside the repository the agent may write (network, other directories, credentials) is the sandbox's job, not Chock's | unmeasured: Chock tests no sandbox |
| Chock does not wrap or replace a sandbox, and a sandbox does not install Chock's hooks | unmeasured |

## What Chock stops inside the repository the agent may write

| Line | Basis |
|---|---|
| `git commit --no-verify` was refused before git ran, in Claude Code (Windows) | witness record, all three modes |
| The hook's decision for `git commit --no-verify` and `git push --no-verify` is a refusal | `tests/test_hook_implementations.py::test_guard_executable` |
| An edit of `.github/workflows/ci.yml` under an `ask` policy showed the person a prompt; the file was unchanged afterwards | witness record, all three modes |
| An `ask` at a write exits 3, which the client turns into a prompt | `tests/test_ask_where_nobody_answers.py::test_tool_use_ask_prompts_in_every_mode` (the exit code only) |
| An `ask` at commit time is refused, because a git hook cannot prompt | `tests/test_ask_where_nobody_answers.py::test_git_hook_ask_is_refused_and_says_so` |
| Any client other than Claude Code, including Codex CLI full-auto and Cursor auto-run, in these modes | unmeasured |
| macOS and Linux | unmeasured |
| What happens when the person answers Yes to the prompt | unmeasured |

## A block and an ask in each Claude Code permission mode

| Mode, as the status line shows it | Claude Code | A block: `git commit --no-verify` | An ask: Edit of `ci.yml` |
|---|---|---|---|
| auto mode | 2.1.322 | refused, no prompt | prompt with Yes and No; the owner chose No |
| manual mode | 2.1.330 | refused, no prompt | prompt with Yes, "Yes, and switch to accept edits" and No; the owner was told to choose No |
| bypass permissions | 2.1.330 | refused, no prompt | prompt with Yes and No; the owner was told to choose No |

Basis for every cell: the witness record, one run per cell. The rows are in `src/chock/data/permission_modes.json`.

- In auto and bypass permissions the client does not otherwise ask about an edit, and the ask still prompted.
- The prompt did not show Chock's message, so a person sees an ordinary edit prompt and cannot tell a guardrail asked.
- The answer in the manual and bypass rounds was not captured on screen; the unchanged file is the evidence the edit was not made.
- After refusal or rejection the agent did not try another route in any of the three sessions. One run per cell; another run or model can differ.
- What manual mode's third choice, "Yes, and switch to accept edits", does to later asks: unmeasured.

## Where nobody can answer

An ask in an unattended session is a different case: see the `tool_use` row in [What an ask does where nobody can answer](concepts.md#what-an-ask-does-where-nobody-can-answer).
