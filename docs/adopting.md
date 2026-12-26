# Adopting Chock

Two adoption postures, one mechanism:

- **A team protecting its own repos** — fork-as-template, below: your engineers and your
  agents, your policies merge-safe against upstream.
- **An open-source maintainer protecting a public repo** — you do not choose which agents
  contributors bring, but policies are committed content, so your rules travel with every
  clone and fork: ambient rules reach any agent with zero setup, the repo
  [re-arms itself](#arming-a-fresh-clone) for hooks, and the CI gate holds on every fork
  PR regardless of what the contributor runs. Start with `chock init` + `chock add` on the
  repo itself; the template workflow below is optional.

The intended workflow for a team is to **fork the framework repo once** and use it as a template for every consumer repo. This keeps your customizations merge-safe when the upstream framework evolves.

## Start from the template

1. Fork `https://github.com/open-coder-ai/chock` into your org.
2. Clone the fork and use it for a new repo, or `git remote add template <your-fork>` in an existing repo and merge.
3. Run `chock init .` in the consumer repo to scaffold the wiring. It installs no
   policies; copy the ones you want from a catalog into `.agents/policies/<id>/` and run
   `chock sync --repo .`.
4. Commit the result — including `.chock/compiled/` and `.chock/bin/gate.py`. Note that the
   hooks themselves live in `.git/hooks/`, which git does **not** clone: a fresh clone enforces
   nothing until someone runs `chock sync --repo .` in it, which reinstalls the hooks from the
   committed artifacts.

## Stay up to date

Add the upstream framework repo and merge updates into your fork:

```bash
git remote add upstream https://github.com/open-coder-ai/chock
git fetch upstream
git merge upstream/main
```

Resolve any conflicts in framework files by keeping the upstream version and moving your changes into `.chock/config.yaml` or your own policies.

## Golden rule: customize in these places only

| Want to change | Do this | Never edit |
| :--- | :--- | :--- |
| Protected branch names | `.chock/config.yaml` → `defaults.protected_branches` | the installed policy manifest |
| Disable a policy | `.chock/config.yaml` → `policies.disabled` | deleting the policy folder |
| Add a team policy | `chock new policy <id>` | editing an unrelated policy |
| Add a skill or adapter | `chock new` or `install-skills` | generated adapter files |

Customizing only in your own policies and config means `git merge upstream/main` stays clean.

## Runtime requirement

Enforcement at commit/push time needs only **a Python 3.11+ interpreter on PATH** (`python3`, `python`, or `py` — the shim probes each for one that can import `tomllib`). The compiled git hook shims call:

```bash
python3 .chock/bin/gate.py run --gate .chock/compiled/<id>/git-hook/gate.json --event pre-commit
```

On Windows this may be `python` or `py`; the generated shim probes for a working interpreter automatically. No `pip install chock` is required on the machine enforcing the gate; the runner is vendored into the repo.

## Arming a fresh clone

Git never clones `.git/hooks/` — by design, because "cloning a repo executes the repo's
code" would be remote code execution. Chock does not fight that boundary; it shrinks the
gap with three mechanisms, each consented where consent is required:

1. **The ambient arm rule (every agent, zero setup).** The managed pointer block in
   `AGENTS.md` — read by all fourteen adapters — tells the agent:
   `fresh_clone: first session arms hooks from what is committed; a person runs(chock sync) to change enforcement`.
   A contributor's coding agent arms the hooks from what is committed before it can trip them;
   only a person changes what is enforced.
2. **The SessionStart arm hook (Claude Code, automatic).** `chock sync` wires a
   `SessionStart` entry into the committed `.claude/settings.json` that runs the vendored
   `.chock/bin/claude_code.py` when a session opens — consented through Claude Code's
   workspace-trust prompt, the same gate PreToolUse passes through. If the hooks are
   already armed it stays silent; if `chock` is installed it runs `chock sync --committed`
   itself, which installs the git hooks and leaves tracked files as they are, and refuses an
   agent when the config, lock, a policy or a tracked gate file differs from HEAD; if not, it
   prints the command into the session context for a person to run. Agent hook configs, MCP
   registration and the lock are written only by a person's `chock sync`.
3. **Bootstrap piggyback (humans, and every other entry path).** Put `chock sync --repo .`
   wherever contributors already run setup:

   ```jsonc
   // .devcontainer/devcontainer.json — arms automatically in Codespaces
   { "postCreateCommand": "pip install chock && chock sync --repo ." }
   ```

   ```jsonc
   // package.json — arms on npm install
   { "scripts": { "prepare": "chock sync --repo . || true" } }
   ```

   ```make
   setup:  ## make setup
	pip install chock && chock sync --repo .
   ```

None of these is the guarantee. The guarantee is the **CI gate** (`chock sync --ci`),
which runs on the maintainer's side for every pull request and does not depend on the
contributor arming anything.

## The branch-protection gap

The CI gate is only a guarantee once GitHub is told to treat it as one. `.github/workflows/`
is a tracked file: a PR can delete the workflow along with the rest of its guardrails, and
without a **required status check** in branch protection, nothing reports on that PR and the
merge goes through clean -- the CI gate never ran, and nothing said so.

A required status check is a **server-side branch-protection setting**, not a repository file --
no contributor can edit it from a PR, which is exactly why it is the backstop the CI gate itself
cannot be. Mark it once, per repository:

1. **Settings → Branches → Branch protection rules** → your default branch.
2. Enable **Require status checks to pass before merging**.
3. Select the job chock's workflow reports (`chock-gate` from `chock sync --ci`'s scaffold, or
   the job name you gave a step using [`action.yml`](../action.yml), e.g. for
   `chock review require` -- see [Reviewer Evidence](reviewer-evidence.md#wiring-it-as-a-required-status-check)).
4. Do the same for every other CI-gate-backed policy you rely on -- each is its own job/check
   unless you combine them.

Until this is set, every row in [Enforcement Surfaces](enforcement-surfaces.md) that credits
`ci-gate` toward `enforced-at-commit` is describing what the workflow *would* do if it ran, not
a guarantee your repository currently has.

## How to verify a fresh clone enforces

After `git clone` in a fresh directory, the committed artifacts are present but the git hooks
are not — `.git/hooks/` is never cloned, so the repo enforces **nothing** until the hooks are
reinstalled:

1. Run `chock sync --repo .` to install the hooks from the committed artifacts.
2. `ls .chock/bin/gate.py` should exist.
3. `ls .chock/compiled/scan-secrets/git-hook/gate.json` should exist.
4. Commit a file containing a credential. `scan-secrets` should block it and print the policy message.

`chock init` and `chock sync` write these un-ignore lines to your `.gitignore`, so a global ignore
rule cannot keep the gate out of your commits. The `bin/` in the Visual Studio, .NET and Java
templates is the usual culprit: it matches `.chock/bin/`, and every agent hook then names a file a
clone does not have. `chock check` reports a hook target that is missing or git-ignored. If your
own `.gitignore` has a broad `.chock/` rule, keep the lines below after it:

```gitignore
!.chock/bin/
!.chock/bin/**
!.chock/compiled/
!.chock/compiled/**
```
