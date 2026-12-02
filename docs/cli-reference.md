# CLI Reference

One entry point, two kinds of command:

```bash
chock <command> [args]
```

**Everyday** commands are the adopter surface — the same verbs the Python toolchain
already taught you (`uv init/add/sync`, `poetry check`, `git status`). **Authoring**
commands serve policy authors and catalog maintainers. Run `chock --help` for the live
list. All commands are deterministic — no AI agent or network required (except `add`,
which fetches from the catalog you point it at).

---

## Everyday

### `init` — onboard a repository

```bash
chock init [repo] [--agents claude cursor copilot] [--agent-agnostic] [--skip-hooks] [--force]
```

Scaffolds a consumer repo — **wiring only, no policies**: creates `.chock/` (config, coverage, vendored runtime), `chock.lock` at the repo root and an empty `.agents/policies/`, writes agent wrapper files, installs the
git hook dispatchers, and runs a validation self-check. Add policies afterwards with
`chock add` (or by copying a policy folder in and running `chock sync`). **Idempotent** —
safe to re-run; it overwrites derived files but never your own policies.

- `--agents` — space-separated target agents (default: `claude copilot gemini`). A wrapper file is written only for an agent that cannot read `AGENTS.md` natively — of those three, Claude Code alone.
- `--agent-agnostic` — generate wrappers for all supported agents.
- `--skip-hooks` — skip git hook installation.
- `--force` — overwrite scaffolded files that have local edits (destructive).

A bare re-run keeps the `supported_agents` already recorded in `.chock/config.yaml` and
preserves any scaffolded file you have edited (reported as `[KEPT]`); `--force` overwrites them.

### `add` — install a policy or skill from a catalog

```bash
chock add <id> [--repo .] [--from URL_OR_PATH] [--ref REF]
               [--verify-sha SHA256] [--force] [--skip-compile]
```

Fetches one artifact from a catalog, copies it into `.agents/policies/<id>` (or
`.agents/skills/<id>`), and compiles it. `--from` defaults to the public catalog and also accepts a
local path, which is what CI and offline installs use.

| Flag | What it does |
| :--- | :--- |
| `--ref` | Pin the fetch to a branch, tag or commit id (a local path too). Without it, `add` resolves the catalog's **default branch**. |
| `--verify-sha` | Refuse to install unless the fetched artifact hashes to this value. Checked *before* anything is written. |
| `--force` | Replace an artifact that is already installed. Refused by default — installed content is yours. |
| `--skip-compile` | Copy only; run `chock sync` yourself afterwards. |

`add` prints the resolved commit and the content hash, and records `source`, `source_ref` and
`source_commit` in `chock.lock`.

> **A catalog policy can contain guard scripts that run on every commit.** `add` installs executable
> content over `git clone`, with no signature verification — see the catalog trust model in
> [SECURITY.md](../SECURITY.md). Pin with `--ref` and check the hash with `--verify-sha` when the
> catalog is not one you control.

### `remove` — uninstall a policy

```bash
chock remove <policy-id> [--repo .]
```

The inverse of `add`: deletes `.agents/policies/<id>` and runs `sync` so the compiled tree,
hooks, index, registry, and lockfile all stop describing it. Refuses (exit 2) for policies
marked `mandatory: true`. To keep a policy installed but inert, use `disable` instead.

### `sync` — make the repo match its policies

```bash
chock sync [--repo .] [--agents claude cursor copilot] [--skip-hooks] [--check]
chock sync --ci       # also install the GitHub Actions CI-gate workflow
chock sync --skills   # also install the bundled authoring skills
```

The one "make it so" verb (`uv sync` semantics): recompiles every enabled policy from `.chock/config.yaml` into
`.chock/compiled/`, reinstalls the git-hook dispatchers, policy wrappers and the in-agent hooks of the agents
`supported_agents` names, uninstalls chock's entries from any vendor it no longer names (deleting a config file that
held only chock's) before pruning that vendor's runtime, regenerates `INDEX.md` and the `AGENTS.md` pointer, refreshes
the registry, and rewrites `chock.lock`. Run after editing a policy, toggling config, or bumping the engine version. A
failed recompile never removes the existing compiled tree — staged and swapped in only on success — and a
lockfile-write failure fails the command. An adopter-edited dispatcher is backed up to `<event>.chock-backup` before
being regenerated; custom steps belong in `<event>.d/`.

- `--check` — write nothing; exit non-zero listing every compiled artifact that no longer matches its manifest. The CI drift gate.
- `--ci` — additionally write the GitHub Actions workflow running every compiled `ci-gate` on pull requests. Idempotent; refuses to overwrite a workflow it did not write. Until this runs, `ci-gate` output is compiled but not enforced.
- `--skills` — additionally refresh the bundled authoring skills in `.agents/skills/`.
- `--skip-hooks` — compile and refresh bookkeeping without touching `.git/hooks`.

### `check` — is this repo sound?

```bash
chock check [--repo .] [--only validate,verify,evals,matrix,mechanisms,index,conflicts,baseline] [--mode MODE] [--event EVENT] [--base REF]
```

Runs every truth check, read-only — `check` never regenerates what it measures (that is `sync`'s job):

| Target | What it proves |
| :--- | :--- |
| `validate` | Artifacts conform to the spec: schemas, budgets, security baseline, determinism, drift. |
| `verify` | Installed packs match `chock.lock` — both source and compiled-artifact hashes. |
| `evals` | Every policy's eval suite passes under deterministic replay. |
| `matrix` | Spec invariants are traceable in the enforcement matrix. Framework-repo homework: auto-skipped (with a note) in repos that have no `spec/enforcement-matrix.md`. |
| `mechanisms` | Every enforcement-matrix row naming a `` `function()` `` names a real, invoked, severity-capable one — presence in `matrix` is not the same as being real. Same auto-skip as `matrix`. |
| `index` | `INDEX.md` and the `AGENTS.md` pointer are fresh. |
| `conflicts` | No two installed policies contradict each other — one allowing what another refuses. |
| `baseline` | The policy set is no weaker than `--base REF`'s: nothing newly in `policies.disabled`, nothing downgraded to advisory, no surfaces dropped. Bare `chock check` skips it with a note; CI runs it against the pull request's base branch. |

- `--only` — comma-separated subset, e.g. `--only validate,verify`.
- `--mode` — frontier validation profile (e.g. `frontier-claude`), passed to `validate`.
- `--event` — hook event context (e.g. `commit`), passed to `validate`; softens pre-existing-drift findings at commit time.
(`chock eval export --format context-report --out DIR [POLICY_ID ...]` exports a policy's tier-3
cases as a context-report run/v0.1 directory — its own command, not a `check` flag. See
[Evals](evals.md#exporting-tier-3-cases-to-context-report).)

### `status` — what is installed, and what happened

```bash
chock status [--repo .] [--only policies,registry,log]
```

Read-only. Default prints the policy table: every installed policy, its resolved state
(`enabled`, `overridden`, `disabled`), coverage level, and whether it is `mandatory`.
`--only registry` lists the artifact registry; `--only log` reports recorded gate outcomes on
both routes, including policies that never fired ([Decision log](decision-log.md): levels, filters); `--summary` adds rates, latency vs timeout, faults and heartbeats; `--verify-log` walks each log's hash chain and exits 1 at its first break ([Decision log](decision-log.md#hash-chain)); `chock witness export` writes one client's redacted log for its agentseam issue ([Decision log](decision-log.md#summary)). `chock incident --since <time> [--until <time>] [--format text|md|json] [--share]` prints an ordered, redacted timeline of the log, chain breaks inline ([Decision log](decision-log.md#incident-timeline)). `chock doctor [--client X]` checks each client's hooks are in place, current and running; `--since before.json` says per concern whether an earlier run still applies ([Doctor](doctor.md)). A stop in force (`chock stop [--agent X] [--reason R]`, `chock resume`) leads the output; so does the machine-wide one, `chock stop --everywhere`, which every Chock hook on the machine reads, in every repository and session, until a person at a terminal runs `chock resume --everywhere` and types `everywhere` (it lifts no per-repository stop) ([Stop](stop.md#everywhere-one-stop-for-the-machine)).

### `enable` / `disable` — policy toggles

```bash
chock enable  <policy-id> [--repo .]
chock disable <policy-id> [--repo .]
```

`disable` adds a policy to `policies.disabled` in `.chock/config.yaml`, recompiles the
enabled policies, and removes its git-hook wiring. `enable` does the reverse. Both are
config overlays — the policy files stay untouched (unlike `remove`). `disable` refuses
with exit 2 if the policy is `mandatory: true`. Both reject unknown ids.

---

## Authoring

### `new` — scaffold an artifact skeleton

```bash
chock new {policy|skill|subagent} <id> [--root .]
```

Creates a valid, empty artifact folder to fill in by hand or with the `policy-init` skill. `new policy` writes
`manifest.yaml` (the gate is its `hook.gate` block) and `evals/suite.yaml`; `new skill` writes a `SKILL.md`, whose
frontmatter *is* its manifest; `new subagent` writes `subagent.yaml`. `new policy <id> --kind <kind>` starts from a tested template instead ([Custom Policies](custom-policies.md)).

### `compile` — low-level single-policy compile

```bash
chock compile <policy-id> [--repo .] [--targets SURFACE ...] [--agents AGENT ...] [--policy-dir DIR] [--output-root DIR]
```

Compiles one policy into the surfaces each target agent supports (git hook, CI gate, pre-tool-use, agent-hooks, `AGENTS.md` rule; nothing for `managed-setting`, which only `emit` writes) and updates the per-agent coverage report. `--agents` takes the same comma- or space-separated names as `init` and `sync`, defaults to the repo's `supported_agents`, and rejects unknown names. `sync` runs this for every enabled policy; reach for `compile` directly only when iterating on a single policy's emitted output.

### `install-skills` — refresh the bundled authoring skills

```bash
chock install-skills [repo] [--skills policy-init optimize ...] [--check]
```

Copies the framework's authoring skills (`policy-init`, `validate`, `eval`, `optimize`)
into the canonical `.agents/skills/` directory — one copy, not one per agent. `--check`
reports drift without writing (CI runs this form).

### `registry` — scan / list / resolve the artifact index

```bash
chock registry scan       # rebuild .chock/registry.json
chock registry list       # list artifacts
chock registry get <id>   # metadata for an id
chock registry resolve <id>
```

`scan` recomputes the registry, including a `sha256` of every deterministic script. CI
diffs the result to catch a stale registry. See [Registry & Lockfile](registry-and-lockfile.md).

### `plugin build` — package policies as installable plugins

```bash
chock plugin build [--repo .] [--policies-dir base] [--format agent-plugins|claude|copilot|cursor|codex|devin|all] [--out-dir DIST] [--policy ID ...] [--out PATH] [--check]
```

Renders each policy as a plugin. The default `agent-plugins` format writes an [Agent Plugins 1.0.0](https://agent-plugins.org) package into each policy folder — additive, `manifest.yaml` stays the source of truth, and a packaged policy is `advisory` wherever it is read: v1 defines no enforcement semantics, so packaging changes no value in `coverage.json`.

The five hook formats ship a byte-identical guard and adapter; since 0.11.0 the policy's own gate rides along too (`scripts/gate.json`, the stdlib runner, a script gate's `implementations/` tree), as does its `skill/` folder. Only the envelope differs. `claude` (`.claude-plugin/`, `PreToolUse` + `Stop`) is read natively by Claude Code, Copilot CLI, VS Code and Grok Build; `copilot` is the Agent Plugins 1.0 layout under `com.github.copilot/hooks/` (`Stop`); `cursor` (`.cursor-plugin/`) takes `beforeShellExecution` per guard and, per gate, `preToolUse` on the write plus `stop`; `codex` (`.codex-plugin/`, `PreToolUse` per guard, `Stop` per gate) reaches a hook engine no other package can, both failing **open** without `git`; `devin` (`.devin-plugin/plugin.json` + `hooks.json`, same two events) is best-effort by the vendor's own design, fail-open, not enforced. They require `--out-dir` (or `--out`); in-place output is refused so a policy folder is never mistaken for a published plugin. `--policies-dir` packages a published directory; `--check` judges without writing. `--policy ID` (repeatable; manifest `id` or directory name, else a named error) narrows the build and skips `--out-dir` stale-package cleanup. `--out PATH` (exactly one `--policy`) writes straight to `PATH` instead of `<out-dir>/<format>/<id>/`.

### `marketplace build` — index a built plugin tree

```bash
chock marketplace build [--dist .] [--name chock] [--tree claude|cursor|codex|devin] [--url URL] [--check]
```

Scans `<dist>/<tree>/*/` and writes that vendor's index: claude →
`.claude-plugin/marketplace.json` + `.github/plugin/marketplace.json` (Copilot CLI's
path), cursor → `.cursor-plugin/marketplace.json`, codex → the legacy `.claude-plugin/`
shape Codex reads from git marketplaces. `devin` has no index format: it writes a root
`.devin-plugin/plugin.json` meta-plugin whose `optionalPlugins` point `git-subdir` entries at
each built plugin, and needs `--url` (the marketplace repo's own git URL — never guessed from
`git remote`). Entries derive from built manifests, never hand-listed; an empty tree exits 2;
`--check` reports drift without writing.

### `emit` — write a managed-settings bundle for an admin

```bash
chock emit --managed claude_code --python <absolute path> --on-failure block|allow --out <dir> [--repo .] [--policies a,b] [--platform linux|macos|windows] [--deploy-root <absolute path>] [--lock]
```

Writes, under `<dir>/claude_code/` only: `managed-settings.d/50-chock.json` (the selected policies' guards and gates as exec-form hooks), `bundle/` (each policy's runtime and guard or gate), `deploy.json` (where an administrator places each part, what each machine needs, what `--on-failure` does, the caveats, the undo step) and `labels.json`. It deploys nothing, elevates nothing, and refuses an `--out` that is a filesystem root or resolves into a system folder (the per-OS list in `src/chock/data/managed_channels.json`), names a file, or already holds `claude_code/`. `--python` is required: the absolute interpreter on the target machines, which every hook starts directly, so neither PATH nor git config picks it. `--on-failure` is required: `block` sets `onFailure: "block"` on the `PreToolUse` hooks and refuses a matched call when the interpreter or a bundle file is missing; `allow` sets neither and lets the call through with a note on stderr. `--lock` also emits `allowManagedHooksOnly`, which blocks every user, project and other-plugin hook on the machine (`deploy.json` lists every documented effect); `allowManagedPermissionRulesOnly` is never emitted. Every label is vendor-docs evidence, unwitnessed, at most best-effort; a local administrator can still edit or remove the file, and a machine that also receives server-managed or MDM policy skips it by default.

### `gateway run` -- the MCP gateway proxy

`chock gateway run --repo . -- <cmd>` wraps one downstream MCP server, refusing matching `tools/call` requests; fails closed (no proxy, no MCP).

### `review` — record and check what a review rests on

```bash
chock review emit    [--repo .] [--base origin/main] [--checks ...] [--kind agent|human] [--by NAME]
chock review verify  [--repo .] [--base origin/main] <evidence.json>
chock review require [--repo .] [--base origin/main]
```

`emit` writes evidence to `.chock/evidence/<diff>.json`, plus a `command_set_hash` over any
declared `required_checks`. `verify` re-derives each `verified` claim; attested (human-judged)
claims print under **NOT verified**. `require` is the CI-side gate: present, valid, sufficient
(hash matches), passing, and attested, in order. Full format: [Reviewer Evidence](reviewer-evidence.md).

### `compliance report` — compliance coverage

```bash
chock compliance report [--repo .] [--framework owasp_asi] [--json]
```

Lists the framework controls and which installed policies claim to cover them. Each control's state is `covered`,
`partial`, or `uncovered` (per-claim `coverage` on a policy is `partial` or `full`). The command fails closed with
exit 2 on a missing `--repo`, an unknown framework nothing claims, or an unknown subcommand. In a repo that has been
synced, a claim also requires the policy's compiled output to exist — a declared control whose compiled mechanism
was deleted is not counted.

Builtin frameworks (one per data file in `src/chock/authoring/data/`, each enumerated from its publisher's primary
source): `owasp_asi` (ASI01–10), `mitre_atlas` (170 techniques, from the official machine-readable dataset),
`nist_ai_rmf` (the 72 AI RMF 1.0 subcategories), `eu_ai_act` (a curated set of technical-obligation articles). A
policy claims controls in its manifest's `compliance:` block, keyed by framework name — unknown framework names
still validate, so private frameworks work with `--json` and your own control list.

## Pre-launch aliases

The pre-consolidation names (`validate`, `recompile`, `install-hooks`, `install-ci`, `refresh`, `verify`, `eval`, `check-matrix`, `policies`, `gate-log`) still dispatch, hidden from `--help`; use the verbs above.

## Typical workflows

**Onboard and prove enforcement**

```bash
chock init .
chock add protect-main-branch
git checkout main && git commit -m x   # blocked by protect-main-branch
```

**Author, validate, compile a new guard**

```bash
chock new policy block-console-log
# …edit manifest.yaml (hook.gate) + evals…
chock check
chock compile block-console-log
```

**CI pipeline (see `.github/workflows/ci.yml`)**

```bash
ruff check . && ruff format --check .
chock check
chock sync --repo . --check
chock registry scan   # then diff to detect drift
pytest -q
```
