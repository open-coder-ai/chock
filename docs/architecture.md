# Architecture

Chock has one job: let you **author a governance policy once** and **enforce it on every AI
coding agent** that touches your repo — your team's or a contributor's — with proof of
exactly where each guarantee holds.

<div align="center">
  <img src="assets/readme/v2/where-chock-sits.png" alt="A coding agent's harness drawn as component cards in three layers: input (you, the prompt, the session), core (context, the agent loop and the model) and execution (the tool gate, tools, external tools over MCP and subagents), with arrows showing how they talk to each other, beside the repository and pipeline (git commit, git push, CI, main branch). Small diamonds on each card are the hooks on that component: filled where Chock runs today, hollow where a policy of your own can run. The model has none, because Chock never touches it." width="820">
</div>

Each card is a component of a coding agent's harness; the badges on a card are the hooks on that component. A filled badge is a point Chock runs at today; a hollow one is a hook a policy of your own can use. The model has none: Chock never touches it.

- **Session start**: arms the hooks from what is committed. *Where the agent has hooks.*
- **Session end** (not used): agentseam exposes this point; no shipped Chock code acts on it. *Where the agent has hooks.*
- **Prompt submitted**: judges the prompt where the agent can refuse one. Witnessed live in Claude Code. Untested in other clients. *Where the agent has hooks.*
- **Instructions loaded** (not used): agentseam exposes this point; no shipped Chock code acts on it. *Where the agent has hooks.*
- **Before context is compacted** (not used): agentseam exposes this point; no shipped Chock code acts on it. *Where the agent has hooks.*
- **Before a tool runs**: Chock judges the call: allow, ask or block. A refusal goes back to the model with one line on what to do instead. *Where the agent has hooks.*
- **After a tool runs**: records what ran, for checks that read the session. It never changes a verdict. *Where the agent has hooks.*
- **After a tool fails**: records the failed call the same way. *Where the agent has hooks.*
- **Before a skill's shell runs**: judges a skill's inline shell like a tool call. Claude Code 2.1.332 or later. *Where the agent has hooks.*
- **A file changes** (not used): agentseam exposes this point; no shipped Chock code acts on it. *Where the agent has hooks.*
- **Subagent starts** (not used): agentseam exposes this point; no shipped Chock code acts on it. *Where the agent has hooks.*
- **Subagent stops** (not used): agentseam exposes this point; no shipped Chock code acts on it. *Where the agent has hooks.*
- **End of the turn**: reads what the turn left in the working tree and refuses to end the turn on a finding. A backstop. *Where the agent has hooks.*
- **Rules in context**: a short rules block Chock writes into AGENTS.md. Advisory. *Every agent.*
- **MCP gateway**: a proxy that judges calls to an MCP server. *Where a server is set up through it.*
- **At git commit**: the git hook. *Every agent, and people.*
- **At git push**: the pre-push hook. *Every agent, and people.*
- **In CI**: the same gates on the pull request. *Every agent.*

The same points in session order:

<div align="center">
  <img src="assets/readme/v2/session-path.png" alt="A session as an ordered path with checkpoints. Inside your agent: you open a session, type a request, the agent loads its rules, the model picks the next action, a tool runs (repeating until done) and the agent ends its turn; then in your repository: git commit, git push, CI on the pull request and the main branch. Diamonds on the arrows are the hook points: filled where Chock runs today (session start, rules, before and after a tool, stop, the MCP gateway, commit, push, CI) and hollow where a policy of your own can run; the other agent events sit in a row of more hooks." width="820">
</div>

<div align="center">
  <img src="assets/architecture.svg" alt="Author a policy once, compile it, and enforce it on every agent's native surface." width="820">
</div>

## The three stages

### 1. Author

A **policy** is a small, self-contained folder under `.agents/policies/<id>/`. Depending on its
`artifact` type it carries a manifest, an optional deterministic script, and an eval suite. One
policy is the single source of truth for one rule — you never copy it into per-agent config files.

### 2. Compile

`chock compile <id>` reads the policy and **emits the strongest control each target agent
supports**, across up to ten [enforcement surfaces](enforcement-surfaces.md):

- `git-hook` and `ci-gate` — the universal hard floor (every agent)
- `ambient-rule` — the compiled `AGENTS.md` block (advisory)
- `pre-tool-use` (nine agents, Claude Code and Cursor among them) and `agent-hooks`
  (Copilot CLI, VS Code) — agent-native hard controls
- `stop` — the end-of-turn backstop that reads what the turn wrote (nine agent names)
- `prompt-submit` — judges the prompt a person submits before the model reads it; written only for agents agentseam grades able to refuse one
- `managed-setting` — not compiled; `chock emit --managed` writes it for an admin to deploy, and it credits nothing
- `gateway` — modeled for budgets/egress (future)
- `mcp-gateway` — a stdio proxy the client launches instead of the real MCP server; emitted, but credits no agent until its per-client witness ships

It also writes a **coverage report** (`.chock/coverage.json`) mapping every policy × agent onto
an ordered ladder — `enforced` › `enforceable` › `fail-to-ask` › `best-effort` for in-agent
controls, plus `enforced-at-commit`, `advisory` and `none` — so a guarantee is never a guess.
Each grade is derived from the mechanism (what the agent does with our verdict, what it does
when our hook dies, and what our own guard says when it cannot decide), never asserted per
agent. See [Coverage Levels](coverage-levels.md).

### 3. Enforce

The compiled artifacts run where the agent actually operates: a **git hook** (pre-commit,
pre-merge-commit, and pre-push — clean merges are gated too) stops a bad commit (or asks or warns, per the gate's `action`), a
**CI gate** re-runs the same check over a pull request's commit range — the un-bypassable backstop
for a hook skipped with `--no-verify` — and **Claude PreToolUse** stops a risky command *before* it
runs. The CI gate is wired up by `chock sync --ci`, not by `compile`: until that has run the
surface is compiled and inert, and the coverage report says so.
A gate's `action` sets the verdict: `block` (the default), `ask` (a person decides) or `warn`
(the reason is shown and the action proceeds); a script gate picks its own by exit code, capped by
that `action`. At the agent events a gate can also match any tool by name (`tool_call`, e.g. MCP
tools or `WebFetch`) on the vendors that record a tool vocabulary. A commit is judged as an agent's
when `CLAUDECODE`, `AI_AGENT` or a configured variable is set, and a waiver the agent adds is then
not honoured. Details: [Enforcement Surfaces](enforcement-surfaces.md).
The git-hook shim calls the vendored **Python runner** (`.chock/bin/gate.py`), which
reads the compiled `gate.json` and executes the deterministic check. No `pip install` is needed on
the consumer machine — only a Python 3.11+ interpreter on PATH (the shim probes
`python3`/`python`/`py` for one that can import `tomllib`).

The CI gate runs the same runner in `--event ci` mode, diffing a PR's `base...head` range instead
of the (nonexistent, in a CI checkout) staged index. `chock sync --ci` writes the GitHub
Actions workflow that invokes it; the coverage report only credits `ci-gate` toward
`enforced-at-commit` once that workflow is actually present, the same check `pre-tool-use` already
gets — a control nothing wires up enforces nothing.

The CI gate emits SARIF (`chock check --event ci --format sarif`), and a baseline step fails a pull request that disables or narrows a policy (`chock check --only baseline`). `chock mcp` serves read-only guidance to the agent; `chock sync` registers it per client, opt-in.

## Why "author once" matters

The AI-agent ecosystem is fragmented: Claude reads `CLAUDE.md`, Cursor reads `.cursor/rules`,
Copilot reads `.github/copilot-instructions.md`, and most agents read `AGENTS.md`. Worse, those files
hold **prose** an agent can ignore. Chock separates the **what** (your policy) from the
**where** (each agent's surface), and compiles the strongest *deterministic* control available on
each — falling back to advisory prose only when nothing stronger exists.

## Two-tier model: framework vs vendored runtime

```text
┌─────────────────────────────────────────────────────────────────────┐
│  Framework repo / package  (chock CLI, source of truth)     │
│  ┌────────────┐  ┌────────────┐  ┌─────────────┐  ┌──────────┐    │
│  │ scaffold   │  │ validate   │  │ compile     │  │ packs/   │    │
│  │ new/init   │  │ schemas    │  │ emitters    │  │ _skills/ │    │
│  └─────┬──────┘  └─────┬──────┘  └──────┬──────┘  └────┬─────┘    │
│        │               │                │              │          │
│        └───────────────┴────────────────┴──────────────┘          │
│                                    │                                │
│                         src/chock/gate/runner/               │
│                                    │                                │
└────────────────────────────────────┼────────────────────────────────┘
                                     │ assembled into one file at compile time
                                     ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Consumer repo  (no package install required at enforcement time)    │
│  .chock/bin/gate.py  ←──  vendored stdlib-only runner        │
│  .chock/compiled/<id>/git-hook/gate.json  ←── compiled gate  │
│  .git/hooks/pre-commit  ←── small shim that calls the runner        │
└─────────────────────────────────────────────────────────────────────┘
```

The **framework** side is the authoring and compilation toolchain — `packs/` holds the
authoring skills (`_skills/`), not baseline policies; the framework ships no policies. The **consumer** side is a
vendored, Python-3-only runtime that requires no pip install and no network at commit time.

## Pointer model

`AGENTS.md` holds a single managed pointer to `.agents/policies/INDEX.md`. `chock sync`
compiles every active rule (full text), every gate, and every skill into that index, capped by
`index.max_tokens` in `.chock/config.yaml`. `INDEX.md` is the ambient attention surface for
the agent; git hooks remain the guaranteed enforcement floor. The pointer is constant
so adapters never have to be rewritten when rules change.

## The components

| Component | Path | Role |
| :--- | :--- | :--- |
| **CLI** | `src/chock/cli.py` | One entry point; dispatches to each activity |
| **Scaffold** | `src/chock/scaffold/` | `init` / `new` / `install-skills` (deterministic) |
| **Compiler** | `src/chock/compile/` | Surfaces + per-surface emitters + coverage |
| **Validation** | `src/chock/validation/` | Spec/schema/budget/security/eval checks |
| **Registry** | `src/chock/registry/` | Artifact index + content hashes |
| **Lockfile** | `src/chock/lock.py` | Reproducible, hash-pinned installs |
| **Hooks installer** | `src/chock/hooks/` | Git dispatcher + policy wrappers |
| **Gate build** | `src/chock/gate/build.py` | Loads `hook.gate` from `manifest.yaml` and bakes `gate.json` |
| **Vendored runner** | `src/chock/gate/runner/` | Self-contained runtime that `chock.gate.assemble` builds into one file, `.chock/bin/gate.py` |
| **CI installer** | `src/chock/scaffold/install_ci.py` | Writes the GitHub Actions workflow that runs `ci-gate` |
| **Policies** | `.agents/policies/<id>/` | Installed from a catalog; owned by the adopter, never shipped |
| **Spec** | `spec/` | Neutral format, JSON schemas, enforcement matrix |

## Design principles

- **Deterministic-first.** If something can be a committed script, it is one. LLM steps are reserved
  for irreducible judgment (e.g. authoring new policy content via a skill).
- **Defense in depth.** Controls target a primary surface *and* a stronger backstop where possible
  (e.g. a git hook plus a Claude PreToolUse guard that refuses `--no-verify` before it runs, since
  `--no-verify` skips the hook).
- **Attestable.** Every control traces from a spec invariant → schema → check → template → CI (the
  "five-place rule"), and the coverage report makes enforcement auditable.
- **Cross-platform.** Declarative gates run through the vendored Python runner; hand-written guards
  still ship bash **and** PowerShell siblings. `.gitattributes` pins scripts to LF so hashes are
  byte-identical across operating systems.

## The CLI is a package manager, not a runtime

The deterministic parts (scaffold, compile, validate, install) live in the **CLI**. The generative
parts — authoring a bespoke policy from an interview — live in **skills** that the CLI *installs into
your own agent* and that your agent runs. Chock ships no LLM of its own.

See [Core Concepts](concepts.md) for the vocabulary and [Enforcement Surfaces](enforcement-surfaces.md)
for the coverage model in detail.
