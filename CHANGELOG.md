# Chock changelog

## 1.5.0 - 2026-12-27

- `chock check` and `chock sync` no longer end in a traceback on a repository last synced with chock before 1.0
  (1.2.0, 1.3.0 and 1.4.0 did); the old hook entries are reported as drift, and `chock sync` rewrites them.
- `chock sync --committed`, which the session start also runs, now installs the git hooks only and leaves tracked
  files as they are, whichever chock version is installed. It says in one line when this version would write others.
  An agent is refused when a tracked file under `.chock/compiled` or `.chock/bin` differs from the commit. Agent
  hook configs, MCP registration and `chock.lock` are written only by a person's `chock sync`.
- Chock now builds on agentseam 0.6.0. For Copilot: an ask and a deny at `PreToolUse` and a refusal at `Stop` are
  answered at the top level as well as nested (agentseam writes both, so Chock no longer adds its own copy), and the
  nameless camelCase `userPromptSubmitted`, `sessionStart`, `sessionEnd`, `subagentStart` and `subagentStop` payloads
  are read as those events. Chock's own `.github/hooks/chock.json` already said `"version": 1` and is unchanged. The
  new top-level ask and the nameless shapes have not been seen in a live Copilot client.
- `chock plugin build` also emits the merged `chock`, `chock-guidance` and `chock-scanners` plugins for Claude Code, Codex, Copilot, Cursor and Devin when the repository it builds from holds `plugins/membership.yaml`: every member off by default, each labelled production or draft. The per-policy plugins are built beside them, unchanged. `chock marketplace build` lists the three first.
- A repository with only a Chock plugin no longer shows an untracked `.chock/`: the runtime writes a
  `.gitignore` holding `*` into `.chock/state/` and `.chock/log/`.
- A writer of a plugin's choice file or session note now waits up to 3 seconds for another one, by the clock. It gave
  up after 20 tries, about half a second, and on a loaded machine left every member on for that call.
- New optional gate field `at_ci: block`, beside `action: ask` only: people are still asked while they work, and at
  `ci` a violation fails the check instead of annotating it. A rollout level lowers it as it lowers a block.
- A command guard now runs in the folder the agent works in. A hook installed in a repository follows the agent only
  into folders of that repository. A plugin's guard takes that folder when it is in the project's repository, else the
  project's root; a plugin hook started in the plugin's folder judged relative paths and git state there, and still
  does where no project is named. Nothing in the project can be imported by a Python guard, and a relative `PATH`
  entry picks no program from it.
- A merged plugin has one `customize-guardrails` skill in place of one per guard: each guard's own words, and its Markdown files, are sections of `references/policies.md` beside it, to be read when a guard refuses. In a plugin built by `chock install --selection`, an advice member keeps its own skill. Per-policy plugins are unchanged.
- `chock-guidance` is now text only, for every format: one skill per group, no hooks, gate, settings guard, session start or runtime. It advises and does not block. Its groups come from a `guidance_groups` list in `plugins/membership.yaml` (`name`, `description`, `ids`); without it `chock plugin build` builds the other plugins and fails for this one.
- A merged plugin's session-start text is now sent in the field each client documents. Claude Code and
  Codex also get one sentence for the person (`systemMessage`). For Codex, Devin and the Copilot-format plugin the
  text is sent in the documented field; not yet seen in the live client. Cursor (3.x desktop, tried 2026-12-30)
  did not call a plugin's session start, so it shows no such text.
- The Claude-format plugin, which GitHub Copilot installs too (`chock install --client copilot`), now also carries
  the session-start text in a top-level `additionalContext`, the only place Copilot reads it; Claude Code ignores
  that field. A live Copilot CLI session showed the text from a top-level-only answer; this two-field answer has
  not been seen in a live client, and VS Code has not been tried.
- The Codex plugin's session start no longer carries a `commandWindows`, which Codex takes on Windows in place of
  `command` and which skipped the plugin's wrapper. A live Codex 0.179.0 session on Windows reported that the hook
  exited with code 1, and no text arrived; why it exited 1 is not known, and this change has not been tried live.
- `chock install` and `docs/agent-plugins.md` now say that Cursor runs no plugin hook while "Include Third-Party Plugins, Skills, and Other Configs" is off, and that no plugin guard runs in its Agents Window.
- A session start whose text cannot be built now says nothing and exits 0.
- The count of refused turn ends belongs to one plugin, bundle and member. It was named after a folder, so
  bundle members, and plugins installed under same-named folders, shared one count and ended a turn early.
- A person can confirm a deleted test file: when deletions are all `test_integrity` found, a commit is refused and
  names `CHOCK_ALLOW=test-integrity`, as a deleted file has no line for a waiver. An agent's commit ignores it, and `ci`
  and the turn's end still refuse.
- `test_integrity` no longer counts a removed comment, docstring or import, or a deleted empty file under a test path.
- `test_integrity` asks instead of blocking, at commit, push and `tool_use`, when tests look merged into `parametrize` rows or a fixture, moved into a helper, or deleted with the code they test, and when a helper file is deleted.
- `test_integrity` now refuses a `return` added first in a test, a test renamed out of collection, dropped `parametrize` rows, and an assertion turned into a comment.
- `test_integrity` refuses a change that leaves a Python test file nested too deeply to parse, which hid removed rows and renamed tests.
- `test_integrity` asks when a test file stops importing a relative module, and an ask now refuses under every event name but the agent hooks and `ci`.
- New gate parameter `ask_on_changed_expected` (off unless set): asks when only a test's expected value changed. Any product edit in the same change silences it. At `ci` and Stop it blocks.
- `test_integrity` no longer refuses a merge of the default branch over the test removals it brings in. A test file is
  set aside when this branch did not touch it, or when the commit holds git's own clean three-way result, and
  `origin/main` (else `origin/master`) holds the other parent and that version. In a file still judged, a line that
  parent itself removed is not counted as lost. Anything else, a removal made while resolving included, is judged.
- The built-in protection of the toggle files (1.3.0) keeps its earlier rule as a floor and adds refusals:
  deleting, moving or rewriting a `.chock` folder or the installed plugin, a parent delete or `git clean` that
  takes one, and more spellings of the switch. A `#` comment no longer hides what follows it, and a very long line
  is refused unread. A plain read, or a delete elsewhere, on a simple line now passes. Its description lists the
  refusals that are wrong and what it misses.
- Every guard in a plugin built by `chock install --selection` is on from the first session, on every machine and over
  a rebuild (one that chock 1.4 built included), and the install output says so. A guard is off only where a choice
  file says `off` and none says `on`: your own file as written, by `chock bundle off` or by hand, and a repository's
  file once committed. Where the client is sent chock's session-start text (Claude Code, Codex, Copilot and
  Devin), it names what is off and the file that says so; elsewhere `chock bundle status` lists what is off. An `off`
  that 1.4 ignored (hand written, or in your own file beside a repository file) now counts. `chock`, `chock-guidance`
  and `chock-scanners` still start with every guard off.

## 1.4.0 - 2026-12-09

- `chock doctor --since before.json` compares today's doctor rows with a saved `--json` run and prints, per target and concern (hooks, permission mode, sandbox, network rules, tool filters), `still applies`, `stopped` or `unknown`. A concern no row reads is `unknown`; exit 1 only when a concern `stopped`. `--json` now records `client_version` when `--client-version` is given.
- An eval `command` case that declares `head_files`, `repo_files`, `files` or `branch` now runs the policy's guard in the repository those fields build (committed files, untracked or modified files, staged files, branch), so a shell guard whose verdict depends on repo state can have an executable case. A `command` case that declares none of them runs as before, in an empty repository.

## 1.3.0 - 2026-11-30

- A picture of where each coding agent can be stopped (`docs/assets/readme/v2/agents.png`), derived into
  `agents.json` from the code; linked from `docs/adapters/README.md`.
- Every ask now reads `Chock policy <id> asks: <the policy's message>` (or `... asks before this <write|call|prompt>.` when it has no message), on the write, `tool_call` and `prompt_submit` gates; the guard path's wording is unchanged. The reason names the policy and its own message, never the written text or the tool argument. Block and warn texts are unchanged.
- `chock init` and `chock sync` add `.claude/settings.local.json` to the repo's `.gitignore` (and to an existing
  `.dockerignore`) when it targets Claude Code: Claude Code saves approved commands there, secrets included. A
  tracked copy is not touched; the two commands to untrack it are printed.
- Copilot witness rows name the client version they were seen on (1.0.94; behaviour on 1.0.116 and later unwitnessed). The docs say to start Copilot CLI from the repository root: from 1.0.116, `--trust-folder` in a subdirectory no longer runs the root's hooks. No grade or tier changed.
- `chock doctor --live` is out of preview. Every target now ends with an `armed` row, `yes`, `no` or `unknown`
  (`"armed"` in `--json`): `yes` needs the hooks seen refusing and a session-start heartbeat, so a fresh install
  reads `unknown` until a session has started. A target with a `prompt_submit` gate also gets two prompt probes,
  a policy's refusing eval prompt and `hello`, for the clients agentseam recorded a prompt payload for. A plugin's
  hook commands are still never run.
- An incident overlay renderer (`docs/assets/readme/incident-overlay.mjs`, `render-incident.mjs`) that draws one incident on the published harness figure from a small JSON, and its first picture, `v2/incidents/claude-settings-secrets.png`.
- A line a change only moves or re-indents is no longer judged as added, on commit, push, `ci`, `--floor` and agent writes: it must match a removed line of the same file (a rename is one file) after stripping leading and trailing whitespace, one for one, so a copy that keeps its original or a moved line that is also edited is still refused. The `--floor` per-commit history pass is unchanged.
- `--floor` refusals from a policy that can be waived now say that a waiver the pull request adds was not honoured and how a person lands it. An ask where nobody can answer now says what it did and names the policy: refused at a git hook and at `--floor`, passed with a note at `ci`, a warning at Stop.
- The witness for what a block and an ask do in each Claude Code permission mode is recorded (`src/chock/data/permission_modes.json`): on 2026-11-20, Claude Code 2.1.322 (auto mode) and 2.1.330 (manual mode, bypass permissions), Windows, `git commit --no-verify` was refused with no prompt and an edit of a protected workflow file prompted, in all three, one run each. The README says so, and the new page `docs/beside-a-sandbox.md` lists each line with its basis or "unmeasured". Other clients are not witnessed.
- A gate's `on` accepts `prompt_submit` (`content_regex` and `script` kinds): it judges the prompt a person submits, before the model reads it. The hook is written only for agents agentseam grades able to refuse a prompt (Claude Code, Codex CLI, Cursor, Devin, Factory Droid, Gemini CLI, OpenHands, Tabnine, Windsurf); Cline, Goose and Grok can only notice one and get no entry, which `chock sync` says. The refusal carries the gate's message, never the prompt, and the decision log never stores it. Eval cases take `event: prompt_submit` with a `prompt`. Untested in a live client except Claude Code, whose refusal of a prompt was witnessed on 2026-11-26; `file_changed` stays detect-only and is not a gate event.
- Claude Code's `prompt_submit` gate is witnessed: on 2026-11-26 (Claude Code 2.1.332, Windows) a prompt holding a credential was refused before the model saw it, and the decision log kept no prompt text. `chock sync` no longer prints "prompt-submit: untested" for Claude Code; the spec, `docs/enforcement-surfaces.md` and the README figure say witnessed there. Every other client stays untested, and the witness does not cover other platforms.
- An incident picture for an agent that committed a key to a public repo (`v2/incidents/together-agent-credential.png`), with no product name in it: the incident overlay takes optional `legend`, `backstop`, `quotes`, `footer_accent` and `dense` spec fields, defaults unchanged.
- The ask table in docs/concepts.md gains a row for `tool_use` in an unattended agent session: the client's prompt waits for a person with no time limit, so the call neither runs nor is refused. Recorded as seen (Claude Code 2.1.332, auto mode, cloud session, 2026-11-26), not tested; run an unattended agent only with policies that block, not ask.

## 1.2.0 - 2026-11-18

- `chock add <id>` with no `--ref` from the default catalog now fetches the catalog release tag
  `v<chock version>`, prints the tag and the commit it resolved to, and records both in
  `chock.lock`. If that tag does not exist it fails and names `--ref <40-hex commit>` or
  `--ref main`; it never falls back to the moving branch. `--ref`, and `--from` another catalog,
  are unchanged.
- A gate judges a file that git reports as renamed (`-M`) against its old path's content, for a script gate and a
  `content_regex` gate, at commit, at the turn's end and on the CI range. A pure `git mv` of a file holding an old
  finding is no longer refused as new work; a new finding added in the move is, and a copy (old path kept) is judged
  as new, as before.
- A script gate's baseline for a file git reports as renamed is its old content at its old path. A rename into a
  refused name (a finding keyed by the new name) is new work again and is refused, while a pure rename of a file
  holding only old content findings stays allowed.
- A script gate's finding may carry a `tier` (`block`, `ask` or `warn`). When every finding the change adds carries
  one, the verdict is the highest tier among them, so an old block-tier finding in a touched file no longer turns a
  new ask-tier finding into a block. A script that reports no tier, or tiers only some findings, keeps its exit code
  as the verdict, as before. See `spec/gate-dsl.md`.
- `chock.lock`'s `engine` field is now true and read (IR-F71): `sync` writes `>=<major>.<minor>,<<major+1>`
  derived from the running engine (`>=1.1,<2` at 1.1.x, was the stale `>=0.1,<0.2`), and `chock check --only verify`
  fails with one line naming the running engine, the lock's constraint and the fix (`pip install` a matching chock,
  or `chock sync --repo .` with the newer engine) when the engine is outside it. A lock that still says `>=0.1,<0.2`
  passes with a one-line note to run `chock sync`; a missing or unparseable constraint fails.
- `chock sync` refreshes every committed `.chock/bin/` runtime that `chock sync --check` compares,
  `gate.py` included: a repo with no gate policy no longer fails the check with "differs: bin/gate.py"
  after an engine upgrade (IR-F73).
- The hook runtime's start marker explains why it ignores `OSError` (no launcher on fd 9 is not an
  error), clearing CodeQL py/empty-except; behaviour unchanged (IR-F74).
- Each defaulted manifest field is warned about once per command, always with the artifact's path:
  `chock check` no longer repeats a skill's eleven `manifest_default` warnings, two copies of them with
  no path (IR-F75). The registry scan's copy now goes to stderr with the others.
- On a console stream that is not UTF (a Windows code page such as cp1252), chock prints ASCII for its
  own symbols: the eval table's truncation reads `...`, not U+2026 shown as another letter (IR-F76).
- README: "How it works" opens with a picture of a coding agent's harness: component cards in layers (input, core,
  execution) with short arrows between neighbours, beside the repository and pipeline. The hooks of each component
  are badges on its card: filled where Chock runs today, hollow where a policy of your own can run; the model has
  none. No prose was added: the README stays at its budgets. The figure is `docs/assets/readme/v2/where-chock-sits.png`,
  rendered by `render.mjs` and `where-chock-sits.mjs` from `where-chock-sits.json`. `docs/architecture.md` shows it,
  lists every hook, and shows the same points in session order (`v2/session-path.png`). Tests assert the badges equal
  agentseam's events plus the other points, the filled set equals what the engine handles, and that no two shapes of
  either layout are too close.
- README: the catalog numbers are derived from chock-catalog `38fb487` (the chock 1.1.0 catalog):
  4,602 eval cases (was 4,572), 4,420 replayed automatically (was 4,390); 71 live policies, tiers,
  labels and incident rows unchanged.
- README: the quick start's `chock add` line no longer carries `--ref` and `--verify-sha`; the text under
  it says what the command pins by default (the catalog tag `v<chock version>`) and that `--ref` and
  `--verify-sha` still pin by hand. `docs/quickstart.sh` and the panel sources in
  `docs/assets/readme/render.mjs` follow.
- README: a short section after the quick start names `chock doctor`, `chock doctor --live` and the
  `rollout:` line in `.chock/config.yaml`.
- Witness ledger: one row, Claude Code v2.1.317 on Windows, 2026-11-11: `PreToolUse` refused
  `git commit --no-verify` on the PowerShell tool and no commit was made (chock `295b38c`). The README
  sentence on where repo hooks were tested now names it.
- Witness ledger: a second row, Cursor 3.30.14 on Windows, 2026-11-14: the repo's `beforeShellExecution` hook refused
  `git commit --no-verify` and no commit was made (chock `cc127e4`). Surface `agent-hooks`, the name the ledger's
  readers (`sync_notes`, `derive.py`) key on for repo hooks.
- README: the new section is kept to a short paragraph; the FAQ keeps its six entries. The "estimate what a late
  finding costs" paragraph and a sentence repeating the comparison link were removed to stay within the README
  budgets (1,600 words, 300 lines).
- Witness ledger: a third row, Codex CLI 0.169.0 on Windows, 2026-11-14: the repo's `PreToolUse` hook refused
  `git commit --no-verify` and no commit was made, after the project's hooks were trusted (chock `cc127e4`).
  `derive.py` now groups the ledger's clients by the platform each records, without versions, and carries the trust
  condition.
- `chock doctor --live` (preview): for each sync-route target `doctor` lists, runs chock's own
  pre-tool hook commands from the client's config file, as written and from the repo, in the
  client's shell, on that client's own payload. Only an entry byte-equal to what this engine's
  installer renders for that target is run, and only when the launcher and vendored runtime are
  this engine's; any other hook command is counted in an INFO row and never run. The installed
  policies' guard code runs, as it does in `chock check` evals. It sends the first refusing eval
  case of the first policy the hook runs (it must be refused, by that policy) and
  `echo chock-doctor-live` (it must be allowed): two rows, `live: refuses the canary` and
  `live: allows a harmless command`, each with the fix doctor already prints. Plugin-route targets
  are skipped. It runs no client, sends nothing anywhere, logs nothing (the probe runs at log level
  off and in its own session, whose state file it removes), and does not prove the client calls
  the hook: that is the heartbeat row. The per-vendor payloads and wire denies the tests used are
  now package data (`chock.doctor.payloads`), one source for the engine and the tests.
- `chock check --floor --base <ref> [--head <rev>] [--head-ref <branch>] [--format sarif --output <file>]`
  (preview): judges what a pull request will land. The base must be an ancestor of the head (pass GitHub's
  `refs/pull/<n>/merge` or the merge queue's head; anything else is undecided). Everything comes from the tree
  diff `base..head` (no renames, no external diff or textconv) and the commits in it; no merge-base is computed.
  Exit 0 clean, 1 refused, 2 undecided.
- Control plane: a change (add, edit, delete, mode) to any path in `src/chock/data/control_plane.json` is
  reported as `floor/control-plane-changed` with every path, first. The list: `.chock/**`, `chock.lock`, the whole
  folder of every agent chock or agentseam writes into (`.agents/**`, `.claude/**`, `.codex/**`, `.cursor/**`,
  `.gemini/**`, `.windsurf/**`, `.github/hooks/**` and the rest, plugin folders such as `.claude-plugin/**`),
  `.mcp.json`, `.vscode/settings.json`, `.vscode/mcp.json`, `.env` (at any depth), `.devcontainer/**`,
  `.devcontainer.json`, `.github/workflows/**`, `.github/actions/**`, `CODEOWNERS`; agent folders match at any
  depth (`**/.claude/**`); matched case-blind. A symlink or gitlink at a parent folder of a pattern
  (`.gemini -> cfg`) matches. Every symlink at, inside or above the control plane must resolve, link by link
  from the trees at base and head, to a control-plane path or to nothing; otherwise (and for a loop, an absolute
  or out-of-repository target, or one through a submodule) the run is undecided (exit 2), naming the link and the
  fix. A base whose `.chock` is a link or a submodule is undecided, never first adoption. A control-plane path a
  commit in the range changed is named even when the tree diff leaves it as at the base. Every git call reads
  attributes from the base (`GIT_ATTR_SOURCE`; git 2.42 or newer, else undecided), so `.gitattributes` is off
  the list. Root instruction files (`AGENTS.md`, `CLAUDE.md`) are
  not on it. These files define the guardrails; the floor does not judge whether a change to them is safe. A
  person decides. The base's `.chock/config.yaml` sets `floor.control_plane`: `refuse` (default, exit 1: every
  guardrail change, including a policy upgrade, a `chock sync` regeneration or a workflow edit, needs a
  privileged merge) or `listed` (exit 0, paths still listed and in the SARIF; the adopter relies on code-owner
  review, and content inside listed paths is not judged). `floor.control_plane_paths: {add, remove}` edits the
  list; a `remove` entry that names no default pattern is undecided (exit 2); an `add` entry `name/` means
  `name/**`, a bare folder name is undecided, and an entry matching nothing at base or head is marked so. Every run prints the mode, the
  number of patterns and the base's additions and removals. The head's config is never read.
- The list is what chock knows about, not a proof of completeness. If your workflow installs chock from a file in
  the repository (`requirements*.txt`, `pyproject.toml`, a lockfile, a local action), add that file to the list.
  Renaming or moving a test file reads as a deletion and is refused by test-integrity.
- `--repo` may name a folder below the top level; every diff is computed from the top level. A file git cannot
  read at base or head is undecided (exit 2), never handed to a gate as empty text.
- Everything else is judged by the base's compiled ci gates and rollout, run by this engine; no head file executes.
  `ask` refuses; a gate that crashes, times out or cannot be read is undecided whatever the rollout. A waiver counts
  only on a line present and unchanged in both base and head. Script gates receive deleted paths under `deleted`
  and an environment of `PATH`, `HOME` (and `SYSTEMROOT`) only (script payload contract version 2,
  `spec/gate-dsl.md`).
- A per-commit pass runs the base's content gates (both surfaces) over every blob a commit in `base..head` adds or
  changes outside the control plane (renames read as a delete and an add), read as latin-1, as utf-8 when valid, and, for a blob with a NUL byte, as
  utf-16 in both byte orders and alignments, lines split on `\n` only. A range past the commit limit or a blob over
  64 MiB is undecided, naming the commit and path. Not seen: other encodings, compressed or encoded content, commit
  messages, file names.
- `--sarif` writes a log on every run; an undecided run's says `executionSuccessful: false`. Not covered: a
  Windows short name (`CLAUDE~1/`), `*.code-workspace`, submodule content (docs/floor.md).
- It holds only as a required status check the pull request cannot redefine; that is the adopter's setting, which
  chock does not verify. It judges committed content only.
- `chock history`'s `load_rules` takes the compiled surfaces to read; its own defaults are unchanged.
- `chock check --floor`: a path listed only because an any-depth pattern matched it below the top level
  (`node_modules/x/.claude/...`) is followed by the pattern that matched it (`matched **/.claude/**`). A base
  `remove:` entry that is the old top-level form of a default (`.claude/**`) names the pattern to write
  (`**/.claude/**`). A base `.chock/config.yaml` that is a folder, a symbolic link, a submodule or not UTF-8 is
  undecided (exit 2). When base and head are the same commit the run says that nothing changed. The `--floor`
  help says a link may also open nothing. Release gate G1 (GT-2): regression tests for patterns, config, SARIF,
  abnormal paths and ordinary pull requests, and a map from every behaviour sentence in `docs/floor.md` and the
  `--floor` help to the test that proves it.
- `chock emit --managed claude_code --python <absolute path> --on-failure block|allow --out <dir>`
  (preview) writes, under `<dir>/claude_code/` and nowhere else, a Claude Code managed-settings
  drop-in (`managed-settings.d/50-chock.json`), the hook bundle it runs (`bundle/<policy>/scripts/`:
  runtime, guard or gate), `deploy.json` (where an admin places each part, what every machine needs,
  what the `--on-failure` choice does, what it does not promise, the undo step) and `labels.json`.
  Every hook is exec form: it starts the `--python` interpreter directly, so no shell, PATH lookup
  or git config picks it. `--on-failure` has no default: `block` sets `onFailure: "block"` on the
  `PreToolUse` hooks and refuses a matched call when the interpreter or a bundle file is missing;
  `allow` sets neither and lets the call through with a note. The repository stop's every-tool
  entry is not emitted. The command refuses an `--out` that is a filesystem root or resolves into
  a system folder (any spelling, case-insensitive on macOS and Windows), names a file, or already
  holds `claude_code/`; it elevates nothing and deploys nothing. `--lock` adds
  `allowManagedHooksOnly` (off by default; `deploy.json` lists every effect the vendor documents);
  `allowManagedPermissionRulesOnly` is never emitted. Every label is `best-effort (vendor-docs)`,
  unwitnessed, until a `managed` witness row exists. A local administrator can still edit or remove
  the file. Native `permissions.deny` rules are not emitted yet.
- `chock compile` no longer writes `managed-setting/managed-settings.json`: that file used a shape
  Claude Code does not read.
- Every child interpreter a hook runtime starts (a Python guard, the gate runner, a script gate) now
  runs isolated (`-I`), with its own folder put on the import path explicitly and every `PYTHON*`
  variable removed from its environment, on every route. The hook launcher (`launch.sh`) starts a
  runtime script with `-E -s`, so no `PYTHON*` variable or user site reaches the outer interpreter
  either (its `-m chock` form keeps the environment: it needs the installed package). A hostile `PYTHONPATH`, `PYTHONHOME`,
  `PYTHONPLATLIBDIR` or `PYTHONSAFEPATH` no longer lets a refused command through or turns a refusal
  into a prompt.
- `chock emit --managed claude_code`: the bootstrap now checks every bundled file, so a missing guard
  or `chock_shellparse` follows `--on-failure` like any other missing file. `deploy.json` gains
  `stop_files` (the repository's `.chock/stop.json` and the `~/.chock/stops/` files, each with its
  effect), `client_versions` (2.1.295 for `onFailure`, 2.1.314 for Monitor commands, each quoted with
  the date read) and `not_covered`.

## 1.1.0 - 2026-11-11

- `.agents/policies/INDEX.md` says "Also checked in the agent" only when the policy's effective surfaces
  keep an in-agent one (`pre-tool-use`, `stop` or `agent-hooks`). A `policies.overrides.<id>.surfaces`
  that removed them left the note in place while `chock status` reported the narrowed state (#231).
- A refused agent commit prints the "a waiver it adds was not honoured" note only when the policy defines
  an `allowlist_pragma` or is a `kind: script` gate, which may honour its own waiver comment. A built-in
  policy with no waiver got the note too, pointing a person at a waiver that does not exist. The refusal,
  its message and its exit code are unchanged (#238).
- **`docs/compatibility.md` states the 1.x promise.** It said chock was pre-1.0. It now says what
  a patch, minor and major release may change, which part is machine-checked (patch byte-identity,
  `tests/test_emitter_stability.py`) and which is kept by review. `SECURITY.md` no longer says
  "Until 1.0".
- A hook command that names a pinned policy index (`--multi <index> --index-sha256 <hex>`) judges every member policy in one process and refuses if any member denies, if the index or a member file does not match its pin, or if a member fails (not wired by `sync` yet).
- A multi-policy hook refuses on any fault in its member run, combine or log write instead of exiting with a traceback; each member judges its own copy of the event; the policy index refuses a member file or path argument that is absolute or contains `..`.
- `chock sync` writes one hook entry per event and matcher for the policies that judge a call before it runs. Its command names a pinned policy index (`.chock/index/<vendor>-<event>-<hash>.json`) listing each policy's argv, timeout and the sha256 of every file its single-policy entry was verified by. A policy whose timeout plus a 5 s grace cannot fit the client's entry timeout is refused. A vendor whose hook schema documents no timeout keeps one entry per policy. `chock check` reports an old per-policy config, or an index that no longer matches its sources, as drift for `chock sync` to rewrite.
- Hook start-up is cheaper: the runtime loader executes the already-hashed bytes without importing `inspect`, the POSIX launcher runs the runtime directly instead of a separate Python probe (a candidate that writes no start marker passes to the next; Windows keeps the probe), and the write gate reads each committed file once per process.
- The repo stop's pre-tool check (`--stop-check`) rides the catch-all multi entry when one exists (the entry with no matcher, today token-efficiency's): that process checks the stop once, before any member, and refuses at once with the standalone check's own answer, so a tool call runs one hook process fewer. A fault in the stop check refuses, and a stopped call whose payload cannot be read is refused. Where no entry matches every tool, or the vendor folds nothing (Windsurf), the standalone stop-check entry stays exactly as it was. Applies to sync's repo hooks and to built plugins and bundles alike.
- A timed-out policy child is killed with its whole process tree, and a member's own deadline can be set per thread (groundwork for one hook process per event).
- `chock plugin build` writes `"homepage": "https://chock.sh"` into the Claude Code, Codex, Copilot and Cursor plugin manifests, each of which documents the field. Devin's manifest carries none, since no Devin field reference documents it.
- A built plugin runs one hook per (event, matcher) instead of one per policy: its commands name a pinned policy index shipped in the package (`--multi <root>/scripts/chock_index/<name>.json --index-sha256 <hex> --root <root>`), whose members are paths relative to the plugin root. A bundle folds into one index per (event, matcher) and its per-member toggle still switches a member off. An index that fails its pin, a member file that drifted, a path that is absolute or climbs out of the root, an empty index and an empty root each refuse. A multi-policy hook now refuses an unreadable payload, and keeps what a member wrote to stderr.
- PyPI's Homepage is now https://chock.sh. The README links chock.sh, its builder, `/llms.txt` and
  `/api/index.json` instead of "launching soon", and its Quick start installs the pinned release from PyPI
  (`chock==<version>`) instead of a git commit. A test refuses any README install line that is not the current version.
- The README opens with chock.sh's promise. Its catalog numbers, incident table, agent lists and repository
  table are written by `docs/assets/readme/derive.py readme` from `data.json` (catalog `1e60d21`) and chock's
  own install and witness data; a test fails when they differ. The FAQ links `docs/compare.md`. The PyPI
  classifier is `Development Status :: 4 - Beta`. New issue form: "I tried Chock and…".
- **README numbers leave out deprecated policies.** `docs/assets/readme/derive.py` skips a registry
  entry whose `status` is `deprecated`, so the README counts what chock.sh lists. At catalog
  `1e60d21`: 71 policies (was 72), 11 in the agent (was 12), 38 Claude Code `block` labels (was 39),
  4,390 of 4,572 eval cases replayed (was 4,501 of 4,683).

## 1.0.0 - 2026-11-02

- Entries for unreleased changes now live in `changelog.d/` (one file per change); see
  `changelog.d/README.md`.
- **chock depends on `agentseam==0.4.1`.** 0.4.1 keeps `locked(path)`'s lock file out of the
  config's directory (a per-user lock directory), so an install leaves no file beside a committed
  config. Only the pin changes: `pyproject.toml`, the two `.in` files and the four lock files.
- **`egress_allowlist` is a hook kind the manifest schema accepts.** The engine validates,
  compiles and evaluates it at the mcp-gateway, but `manifest.hook.json` left it out of the
  `hook.gate.kind` enum, so `chock validate` refused every manifest using it (a schema error,
  exit 1). The enum now lists it; the gateway-only rule (no `commit`/`push` in `on`) and its
  closed `params` still apply, and `outside_repo` is now refused on any kind that never judges a
  write (it was accepted and ignored). Only the MCP gateway evaluates the kind, so a policy using
  it earns `advisory` coverage per agent. A test pins the enum to the engine's kinds and param
  schemas, and `spec/` prose quoting a `` `kind: <value>` `` must name one the schema accepts.
- **Security: `chock add --ref` resolves a 40-hex pin as a commit object only.** A pin that looked
  like a SHA was first tried as a branch or tag name (`git clone --branch`), so anyone able to create
  a branch or tag with that name in the catalog remote could substitute different content under the
  pin; `--verify-sha` is a content hash and did not catch it. A 40-hex ref (upper case is lowered) is
  now fetched by id into an empty repo, must resolve to a commit, and `HEAD` must equal it before any
  catalog file is read; otherwise `add` exits 2 and installs nothing. A remote that will not serve
  the commit by id is refused rather than retried as a branch; over git protocol v2 a remote may serve
  an unreachable commit, and whatever is served must still be exactly the pinned commit. A short hex
  ref (7-39 characters) is refused as ambiguous: pin the full SHA. A ref starting with `-` or outside
  git's ref rules is refused, and `--` ends git's options. Exit 2 applies to SHA pins and invalid
  refs; a branch or tag that cannot be fetched still exits 1. Branch and tag refs still work, record
  the resolved commit, and print a warning that they can move.
- **Security: `chock add` runs its git commands isolated from the caller's environment.** An inherited
  `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE` or similar variable made the temp-repo commands act on
  the caller's own repo. Fetch and clone now drop the variables that redirect git (repository,
  object-store, config-injection and exec/template paths), bind every command to the temp repo with
  `--git-dir`/`--work-tree`, create it with an empty template, and run with `core.hooksPath=/dev/null`
  and `core.fsmonitor=false`, so no hook or fsmonitor from a template or user config runs.
  `GIT_ALLOW_PROTOCOL` is set to `https:ssh:file:git` (no `ext::`/`fd::` helpers), system config is
  ignored, and each git call has a timeout (600s fetch/clone, 60s local) that fails cleanly with
  nothing installed. The user's global config, ssh settings and proxy/CA variables are kept.
- **`chock add` and `chock sync` write one spelling of a local pack to `chock.lock`.** A pack added
  from the repo itself was recorded as `"source": "."` with `"source_commit": null`, and the next
  `sync` rewrote it as `"source": "local"` with no `source_commit`, so a clean tree kept producing a
  lockfile diff. A local pack is now always `"source": "local"` with no `source_commit`; an old
  lockfile converges on its next `sync` and is then stable. Catalog provenance (`source`,
  `source_commit`, `source_ref`) is kept across `sync` while the pack still hashes to what was
  fetched; an edited pack is local again.
- **`chock check --event ci --base <ref> --format sarif` writes the ci gates' findings as SARIF 2.1.0.**
  One `run` (driver `chock`, version, `informationUri`) with a rule per policy rule of each gated
  policy's shipped setup contract (`<policy>/<rule>`, title, constraint, first https reference as
  `helpUri`, CWE ids as `external/cwe/cwe-NNN` tags) and a result per finding: `block` is `error`,
  `ask` `warning`, `warn` `note`; repo-relative POSIX `artifactLocation.uri` (a path outside the repo
  falls back to the policy's manifest), `startLine` when known, a `partialFingerprints` entry that
  ignores the line, text with no control or invisible character. A finding the rollout level holds
  keeps the level it would have and carries `rolloutHeld: true`. `--output <file>` writes it to a file;
  the exit code is the gates' own (1 on a block, 2 when a gate cannot judge), never the format's.
  `chock sync --ci` installs a workflow that uploads it with a commit-pinned
  `github/codeql-action/upload-sarif`, `security-events: write` on that job only, `if: always()`, and
  `continue-on-error` on the upload step alone (code scanning may be off or a fork's token read-only).
  `--output` is written through a new file beside the target and renamed into place, and is refused
  (exit 2, nothing written) when the target or any part of its path below the repo is a symlink, a
  `..` is in it, or an existing target is not a regular file. Rule ids are one safe line of at most
  200 characters; `helpUri` must be an https URL with a host. The same workflow now pins
  `actions/checkout` and `actions/setup-python` to commits and sets `persist-credentials: false`. The
  rules' titles and links are read from the checked-out tree, so a pull request can change its own
  SARIF text (never a verdict or exit code).
- **`chock sync` can register the `chock mcp` guidance server with your agents, opt-in.** Set
  `guidance_mcp: true` (one top-level line, read like `rollout:`) in `.chock/config.yaml` and sync
  merges a `chock` server into each wired client's project MCP config: Claude Code `.mcp.json`,
  Cursor `.cursor/mcp.json`, VS Code `.vscode/mcp.json` (`servers`, `type: stdio`), Gemini
  `.gemini/settings.json` and Codex `.codex/config.toml` (`[mcp_servers.chock]` in a marked block).
  The entry is `git -c alias.chock-hook=... chock-hook -m chock mcp --repo .`: the committed launcher
  picks the interpreter at run time (`chock.python`, as hooks do), so no absolute path or home
  directory is committed. Other servers and keys are kept, a second sync changes nothing, and
  `guidance_mcp: false` (or removing the line) removes only chock's own entry. A config that does
  not parse (JSONC comments included), a `chock` server chock did not write or edited (extra args,
  env), forged TOML markers, a symlink on the path, a non-regular file or one over 1 MiB is refused
  with an error and never overwritten, deleted or followed; with the opt-in off, such files are left
  alone without error. Writes go through a same-directory temp file and an atomic rename, with every directory
  opened by file descriptor (so swapping one for a symlink mid-run cannot redirect the write; where
  the platform lacks directory fds the path-based fallback runs); every client is planned before any
  is written, and an I/O error is a clean refusal; a UTF-8 BOM,
  CRLF line endings, key order and non-ASCII text are kept; duplicate JSON keys are refused; only
  lowercase `true` opts in. `chock sync --check` reports drift in these files.
- **`chock check --history` scans the existing git history once.** At adoption, secrets committed
  before chock was installed were invisible: the gates judge a diff, so only new commits were ever
  read. `chock check --history [--since <rev>] [--max-commits N] [--max-blob-bytes N] [--time-budget S]
  [--allow-shallow] [--json] [--report-only]` applies the `content_regex` commit gates installed in
  the working tree's `.chock/compiled` (scan-secrets, block-invisible-unicode and any other gate of
  that kind) to every blob the newest N commits introduced (default 5000; blobs up to 1 MiB) and
  reports commit, path, line, policy and rule, oldest commit first; a line that persists across edits
  is reported once, where it entered. Read-only: `git log --raw` and `cat-file --batch` (list argv,
  never a checkout, a hook or a history rewrite; signature verification, textconv, external diff and
  the repo's gpg programs are switched off), each distinct blob read once, output streamed. Refuses an
  option-like or unknown ref. Matched text is never printed. **Exit codes:** 0 clean (or an unborn
  HEAD), 1 findings (`--report-only` makes this 0, for history that predates adoption), 2 the scan
  could not decide: not a git repository or git missing, a missing or corrupt blob, a shallow clone
  (unless `--allow-shallow`), no installed content gate, an unreadable or non-object gate document,
  a gate pattern that does not compile or runs over 10 seconds on one blob (POSIX), the time budget,
  or any unexpected error. **Coverage gaps, stated in the output:** binary and oversize blobs and
  submodule pointers are not scanned (counted in the text, JSON and stderr); script, ref, dependency
  and test-integrity gates are not applied; only the newest N commits are scanned. The gate patterns
  come from the working tree, so a hostile checkout could ship a slow pattern: the per-blob limit
  turns that into exit 2, and the scan runs no repo code beyond those patterns. `chock check -h`
  and the command list mention `--history`.
- **A plugin's Stop hook refuses an unreadable payload in the vendor's Stop grammar.** Plugin
  packages reuse the pre-tool `gate.json` for their Stop hook, so the runtime could not tell it was
  at Stop and answered in the pre-tool grammar (Claude, Codex and Copilot `permissionDecision: deny`,
  Cursor `{"permission": "deny"}`), which does not end a Stop. The Stop command now carries
  `--stop`: Claude, Codex and Devin answer `{"decision": "block"}`, Copilot its nested Stop
  `decision: block`, Cursor exit 2.
- **An unreadable Stop payload is refused at most 3 times, then warned.** Without a readable payload
  there is no session id, so the per-session re-entry ledger could not count it and the turn was
  refused every time. A per-repository ledger in the state directory under `.chock/` now counts refusals in a 600 second
  window: 3 refusals, then the turn ends with a warning (`systemMessage` where the vendor documents
  one; Cursor and Devin get stderr only, Devin with an `approve` answer) and a held `would_block`
  record (`reentry_verdict: unreadable`), never silently. The ledger sits under the state directory under `.chock/`, which
  protect-agent-config's shell guard covers; an agent that could edit it could pre-seed it, the same
  trust the per-session ledger places in its own for clients that send no count. Pre-tool unreadable
  payloads are never capped.
- **A stop ledger that is not a plain file keeps refusing.** Both stop ledgers (the per-session
  `<session>.stop.jsonl` and the unreadable-stop one) are lstat-checked before they are opened: a
  symlink, FIFO, socket, device or directory in the ledger, the state directory under `.chock/` or `.chock` is never
  opened (a FIFO would hang the hook until a client's timeout, which it may read as an allow) and
  nothing is written through it. With nothing countable the Stop is refused, as it is when the ledger
  cannot be written. A client that sends its own count (Cursor `loop_count`) is still believed.
- **Hooks that cannot read their input, or find their package, refuse.** Every vendored runtime
  (`.chock/bin/<agent>.py`, plugin `scripts/<agent>.py`, bundles included) used to exit 0 on an
  empty, unparseable or non-object payload. A run that judges a call (`--guard`, a blocking
  `--gate` or `--tool-call`) now refuses in the deny its client reads at the pre-tool event (Claude
  Code and Codex `permissionDecision: deny`, Copilot both the nested and the top-level CLI form,
  Cursor `{"permission": "deny"}`, Devin `{"decision": "block"}`, Gemini, Tabnine and Grok
  `{"decision": "deny"}`, Windsurf exit 2 on `pre_run_command`), a stop gate in its stop grammar,
  and exit 2 wherever that answer would not refuse; the reason goes to stderr. A spec that declares
  `warn`, a `--record` (PostToolUse) run and a run with no arguments (SessionStart) stay silent and
  exit 0. Unmapped events of a readable payload are still allowed.
- **Plugin hooks refuse when their package is missing.** Claude, Codex, Cursor and Devin plugin
  commands check for the launcher inside git's `sh` and exit 2 when it is absent, where bash-as-sh
  exited 127. The path reaches that check as an argument, never as shell text, so a root holding
  a quote, `$` or backtick neither breaks the hook nor skips it. Copilot's command still exits 0 when `PLUGIN_ROOT` is unset or empty (VS Code's
  agent-plugin format exports no root), and now exits 2 when the root is set but lacks the bundled
  adapter. Cursor's plugin hooks set `failClosed: true` on the pre-tool entry, as the repo-level
  hooks already did.
- **Coverage labels name both points.** A cell whose policy has a commit-time gate and an installed
  tool-use hook reads `enforced-at-commit + best-effort at tool use (live-run)` in `chock sync`
  and `chock enable`/`disable` output. `coverage.json` cells carry `at_commit`, true on every
  `enforced-at-commit` cell, and cells written by an older or newer chock still read. A git hook
  that runs only at push (`block-destructive-commands`' pre-push script) no longer earns
  `enforced-at-commit`, so those cells read `advisory`; no other `level` changes.
- **The baseline check holds rule verdicts.** `chock check --only baseline --base <ref>` also
  reads `.chock/security.json` (java-security) and `.chock/agentic-security.json`
  (agentic-code-security) as their runtimes do, and fails on a verdict the head loosens against the
  base: deny to ask, deny to allow, ask to allow, a pack verdict loosened, or a rule entry dropped
  where silence is looser (agentic-code-security rules carry their own default, so a dropped deny
  entry is flagged). A selection the runtime would refuse fails too. Deleting a committed
  `.chock/security.json` fails, since java-security then falls back to `~/.chock/security.json`, and a
  symlink, directory or other non-regular file at either selection path is an error.
  At the base commit, a selection path that is a symlink, a directory or a submodule, or a `.chock`
  that is not a directory, is an error naming the object (it was read as absent or as text); a
  regular file at `.chock` in the worktree is a named error too.

- **The turn's end is re-judged when the client re-enters the Stop hook.** Claude Code, Codex and
  Copilot (`stop_hook_active`) and Cursor (`loop_count`) re-enter the hook after a refusal, and it
  used to allow every re-entry, so an agent that ignored the first refusal ended its turn with the
  violation on disk. While findings remain, every re-entry is now refused, up to 3 per turn; the
  next one ends the turn with a warning that the findings are still on disk and a commit will
  refuse them: `systemMessage` for Claude Code, Codex and VS Code Copilot, stderr for every vendor,
  and a held `warn` record (`would_block: true`) in `.chock/log/gate-events.jsonl`. Each re-entry is
  logged there under the `stop-reentry` surface with `verdict` `block`, `allow` or `warn` and a
  `reentry_verdict`. The count is kept in `.chock/state/<session>.stop.jsonl` (digests of each
  flagged file's path and content, never the text), keyed on Codex's `turn_id` and Cursor's
  `generation_id` where sent; Cursor's own `loop_count` is believed over it. A ledger that is
  missing, damaged or unwritable never allows silently: it refuses again, or ends the turn with the
  warning. A warn at Stop now also reaches Codex and VS Code Copilot users as `systemMessage`.
  Commit and CI are unchanged.

- **`chock mcp`: plan-time guidance.** A stdio MCP server with one read-only tool,
  `chock_guidance(plan, paths)`. It maps a plan's words and the paths to be touched to the rules of
  the repo's installed `java-security` (read from its shipped `setup-contract.json`), keeps the
  ones the repo's `.chock/security.json` sets to deny or ask (absent = deny; a user-level
  `~/.chock/security.json` or a version-1 selection is not read), and returns at most 12 of them,
  deny before ask, then by match score, then id, each with its verdict, pack, CWE ids and the rule's
  own constraint text, in a response line of at most 4000 bytes. Matching is a rarity-weighted word overlap
  plus pack path globs from `src/chock/guidance/data/guidance_map.json`: no model call, no
  network, nothing written, nothing read outside `.agents/policies/java-security`, the selection
  file and `.chock/config.yaml`. Input is capped (plan 4000 characters, 50 paths of 512, 1 MiB per
  request line, counted in bytes); absolute,
  `..` and control-character paths are refused, and paths are only matched, never opened; a
  symlinked, oversize, too deeply nested or unreadable contract, selection or config is reported as
  an error, never as "no rules", and the server answers every request (an unexpected failure is a
  JSON-RPC internal error) and keeps serving. Not done: `chock sync` does not yet register the server in any client's MCP config (chock
  has no MCP config writer and agentseam records no MCP paths), and `agentic-code-security` ships
  no structured rule metadata to read, so only `java-security` is served. Matching is lexical: a
  plan that names none of a rule's words gets nothing, and an empty result is not a clearance.

- **GitHub annotations from the CI gate.** With `GITHUB_ACTIONS=true`, `chock gate run --event ci`
  also prints one `::error` (or `::warning` for warn, ask and anything the rollout level lowered)
  workflow command per new finding, `file`, `line` and `title=chock <policy>: <rule>` included, and
  appends a policy, new findings, baseline, verdict table to `$GITHUB_STEP_SUMMARY`. GitHub
  shows 10 errors and 10 warnings per step and one step runs every gate, so the gates of a step
  share that budget (a file under `$RUNNER_TEMP` keyed by run, attempt, job and step); every new
  finding not annotated is listed in the summary. Only new findings (the gate's own baseline logic)
  are annotated. Text from a finding, path or rule is escaped so it cannot inject a workflow
  command, and at ci no line of the refusal on stderr can start one either; summary cells cannot
  render a link, image or mention. Output only: an annotation failure is reported and never changes
  a verdict, an exit code, the refusal or the gate log, and other environments print exactly what
  they did.
- **A watch-only rollout mode.** `rollout: observe | ask | enforce` in `.chock/config.yaml` caps
  how far compiled gates escalate: observe turns a block or ask into a warning, ask caps at ask
  (and an ask does not fail CI), enforce (the default, and what an absent, repeated, unreadable,
  unknown or symlinked value means) changes nothing. Not capped: command guards, `tool_call`
  gates, the MCP gateway and a script hook's own exit 1, which still block. A gate the level
  lowered logs `rollout`, `would_action` and `would_block` to `.chock/log/gate-events.jsonl`, even
  with `CHOCK_GATE_LOG=0`, and `chock status --only log` counts them. Nothing the judged actor
  can edit lowers the level: an agent (a tool call, the turn's end, an agent's commit) is held to
  the stricter of HEAD's committed level and the working tree's; at CI the base's committed level
  caps the head's, so a pull request cannot lower its own gates; `CHOCK_ROLLOUT` counts only for a
  person's own commit or push. `chock check --only baseline --base <ref>` refuses a downgrade,
  reading the level the way the runtime does (line by line, not as YAML), so a config the two
  would read differently cannot hide one. `chock status` leads with `ROLLOUT:` and where the level
  came from whenever it is below enforce. The catalog's protect-agent-config and block-no-verify
  must also cover `.chock/config.yaml` and `CHOCK_ROLLOUT` / `CHOCK_GATE_LOG` for agents that set
  no marker.
- **Gate-log report fixes.** `--by rule` credited each rule with the record's total new findings,
  so two rules in one refusal were each shown every finding; each rule now counts its own. Ties in
  the top-files list are broken by path, so the report is the same on every run. `chock status`
  refuses `--json` and `--format md` unless `--only log` is the only section, since mixing the
  policy or registry text into them made the output unparseable. A markdown cell escapes `\`, `[`
  and `]`, so a log value can no longer render as a link, and the text report replaces control
  characters, so a log line cannot send escape sequences to the terminal. `--since` takes 1 or
  more days.
- **A findings refusal leads with the finding.** A script gate's refusal put the policy's long
  message first and the findings last, so an agent read the boilerplate before the `path:line:`
  that mattered. Findings now come first, then a one-line summary, then the policy message. A
  tool-use refusal (and the turn's end) carries the findings and one line on how a person
  customises the rules, with no policy text. At tool use and for an agent's commit, a sentence
  telling the reader to write `chock: allow` is replaced by "ask a person to review it; an agent
  cannot add the waiver", since an agent's waiver is never honoured; a person's commit and CI
  keep the sentence.
- **`chock status --only log` groups and reports.** `--by policy|rule|agent|event` counts blocked,
  asked, warned, `would_block` (its own column once a record carries it), new against baseline
  findings, agents and the top three files per group; `--format md` prints a paste-able markdown
  summary. The log is read locally and only ids, counts and the paths in `matches` are shown, never
  file contents. `chock status` now forwards `--policy`, `--since` and `--json` to the log, which
  only `python -m chock.gatelog` accepted. The runner records `agent` (the `agent_signal` marker,
  when one is set) on every git and script-hook outcome, and `rules` (rule id to count of new
  findings) when a script finding names its optional `rule`; older records group under "unknown".
- **Plugin bundles: install a set once.** `chock plugin build` reads an optional `bundles.yaml`
  (schema-checked: id, version, description, two or more member policies) and packages each bundle
  beside the policies in every format. Claude's manifest documents `dependencies`, so its bundle is a
  manifest-only meta-plugin that installs its members. The Agent Plugins 1.0.0 schema forbids extra
  manifest fields, and no dependency field was found for Codex, Cursor, Copilot or Devin, so those
  merge: one plugin carrying every member's skills, hooks and scripts, each member's scripts, gate
  and sibling packages kept under `scripts/<member>/` and its hook commands re-pointed there. The
  bundle description states each member's enforcement, and its posture sentence is the weakest
  member's. `chock marketplace build` lists bundles first in the index and in `PLUGINS.md`.
  A bundle writes its own `LICENSE`, and only when every member shares one licence and holder
  (dated from the oldest member); a member's notice is never carried over to cover the others. A
  `--bundles` file that does not exist fails the build instead of reading as "no bundles".
  A bundle whose built content changes while its version in the bundles file stays the same
  fails `chock plugin build` (and `--check` reports it as `unbumped`): clients that update a
  plugin by version would otherwise never receive a member's fix. That includes a change that
  comes from an engine update, not only a member's own.
- **Runtime bytecode stays out of git.** `.chock/bin/` holds Python the hooks import, so running a
  hook wrote `__pycache__` there, and the `!.chock/bin/**` rule that keeps the runtime tracked
  re-included it: every adopter saw untracked bytecode after the first hook ran. `chock sync` now
  appends ignores for `__pycache__/` and `*.pyc` under `.chock/bin/` and `.chock/compiled/`, after
  the negations, the way it already did for `.agents/policies/`.
- **A packaged skill's gate note states the gate's action.** Every Claude, Codex, Copilot, Cursor
  and Devin package with a tool-use gate said the policy "is enforced in this client", including a
  gate that only asks or warns. The note now reads "asks the person before the action proceeds" or
  "warns, and does not block" for those gates, and keeps "is enforced" for a gate that blocks.
- **SKILL.md footers say what chock actually enforces.** The footer was picked by artifact type
  alone, so a rule with a command guard, a git script or a gate still read "stays advisory even
  when compiled", and a hook whose gate only warns, or binds only at tool use, still read "becomes
  a git hook that exits non-zero". The footer now keeps "advisory" for the skill alone and names
  what `chock` compiles from the manifest: a guard or git script can refuse, a gate blocks, asks
  or warns, at the surfaces it declares.
- **Plugin keywords use a compliance entry's control id.** A dict-shaped `owasp_asi` entry such
  as `{control: ASI01, coverage: partial}` was stringified whole into `plugin.json` `keywords`.
  The keyword is now the control id, lowercased.
- **The MCP gateway judges a `content_regex` gate inside its scope.** The gateway matched every
  string argument of a tool call, so `pin-github-actions` (bounded to `.github/workflows/*` and
  `.github/actions/*`) refused a README written through an MCP filesystem tool for quoting
  `uses: a/b@v4`. The gateway spec now carries `applies_to.paths`. A call's write target is read
  from the same argument keys the session log uses (`file_path`, `filePath`, `path`,
  `notebook_path`, `target_file`, `TargetFile`). Content is judged only at an in-scope path,
  `forbidden_path_regex` applies to that path, and a path-bounded gate does not judge a call that
  names no path. Gates with no bound behave as before. `allowlist_pragma` stays unhonoured there:
  a waiver the agent writes into its own call must never lift the block.
- **The SKILL.md advisory line shows the gate's paths and no longer cuts a regex mid-pattern.**
  `paths=<applies_to globs>` follows the gate kind; a regex param (`*_regex`, `*_pattern`,
  `*_pragma`) longer than 60 characters renders as `<name>(regex)`, shorter ones in full.
- **`chock sync --check` compares committed agent-hook configs.** It compared only the compiled
  tree, so a vendor hook config still naming a guard script a later sync had replaced passed the
  check while the gate failed closed and denied every shell command. It now runs the real
  installers on a scratch copy of each wired vendor's committed config and reports `differs`
  where chock's own entries disagree; foreign entries and list order are ignored. The repo's own
  hook configs, coverage and `chock_session.py` runtime are regenerated.
- **Hardening: `chock add --from` never stores or prints a URL's credentials.** The `user:token@` part of a
  catalog URL is dropped before the source is written to `chock.lock`, printed, or put in an error message.
- **Hardening: `chock add` finds a pack only inside the catalog.** The fallback lookup (`<area>/<id>`) now
  applies the same containment check as a `registry.yaml` entry, a pack directory that is itself a symlink
  is refused, and the copy never follows a link.
- **Security: `chock add --ref <sha>` accepts only a commit on a branch or tag the source publishes.** A
  remote can serve by id any commit in its repository network, including a fork's or a
  `refs/pull/N/head` commit, so a copied `--from <official url> --ref <sha>` could install code the
  source never published. After the commit is fetched, `add` now fetches the source's branches and tags
  (no blobs) and refuses, installing nothing (exit 2), unless the commit is reachable from one of them;
  `refs/pull/*` and other namespaces never count and there is no override. To use a fork's commit, pass
  the fork's own URL as `--from`. A local directory source is the user's own checkout and is not
  checked; branch and tag refs are unchanged.
- **An agent cannot switch chock off.** `chock sync`, `recompile`, `install-hooks`, `enable`, `disable`,
  `add`, `remove`, `init` and `compile`, the commands that change `.chock/config.yaml`, `chock.lock` or the
  compiled tree, refuse under an agent marker (`CLAUDECODE=1`, `AI_AGENT`, a truthy `CHOCK_AGENT_COMMIT`, a
  configured `agent_commit_env` name) with the rule `chock resume` applies: a person runs them from their own
  shell. The refusal is logged (`policy_id: chock-cli`). `sync --check`, `check` and `status` stay open. One
  actor rule now serves every check: `CHOCK_AGENT_COMMIT=0` unsets that one variable and clears no vendor
  marker, so `CHOCK_ALLOW=<id> CHOCK_AGENT_COMMIT=0` in an agent's terminal no longer answers an ask and
  `CHOCK_ROLLOUT` is ignored there; a person's own shell, which has no marker, keeps both. A refused ask tells
  a person the `CHOCK_ALLOW` line and tells an agent to ask the person, naming no override. For the agent
  asking `chock_guidance`, a `policies.disabled` entry counts only once committed (HEAD), the way the
  committed rollout caps the working tree's. docs/assurance-case.md restates "tamper-evident" to what the
  mechanism gives and lists the bytecode and runtime-pin limits.
- **chock depends on the released `agentseam==0.4.0`.** The build-time dependency was a direct
  reference to an agentseam commit, which PyPI refuses; it is now the PyPI release, and the
  runtime, brand-assets, dev and binary lockfiles carry its PyPI hashes.
- **Antigravity: hooks.json now uses the documented schema, so Antigravity loads chock's hooks.**
  Antigravity rejected the plugin's hooks.json (`invalid hook "agentseam": command hook must specify
  'command'`, a maintainer's witness run, 2026-10-17) because Stop was written as a `{hooks}` group.
  agentseam is pinned to main 945ceb0, which writes Stop handlers bare (`{type, command}`) and gives every
  PreToolUse/PostToolUse group `matcher: "*"`, per antigravity.google/docs/hooks (read 2026-10-17). Both the
  plugin's hooks.json and `chock sync`'s `.agents/hooks.json` follow. Not witnessed yet: the corrected file
  has not been run in Antigravity.
- **Antigravity's plugin is witnessed: `chock install --selection --client antigravity` no longer warns "Untested" or
  asks for evidence.** In Antigravity IDE on Windows 11 (version not recorded), chock's shipped plugin, built on Windows
  (quote-free hook command), refused `block-no-verify` on a shell command before it ran and `pin-github-actions` on a
  workflow write at turn end, not at the write, while `git status` ran (org-plan
  `witness/results/witness-antigravity-2026-10-18.md`). The claim is for a Windows build only. The turn-end and
  fail-mode warning stays.
- **Antigravity on Windows: plugin hook commands are now quote-free, so cmd.exe hands them to git intact.**
  Antigravity IDE on Windows runs a hook `command` through cmd.exe and passes each `"` on as `\"`, so the
  single-quoted git alias split (`unknown option: -f`) and a double-quoted one did too (a maintainer's witness
  run, 2026-10-18; agentseam 683f95b records the cmd.exe runner). Built on Windows, the Antigravity plugin now
  runs `git -c alias.chock-sh=!<refusal> chock-sh <launcher> <args>` with no quote or space in any argument:
  words split by `${IFS}` in git's sh, every cmd.exe operator caret-escaped, and the missing-launcher refusal
  (exit 2) kept. A plugin folder whose path holds a space, quote or cmd.exe metacharacter is refused at install
  with an error naming the path. The fact is store data (`windows_hook_command: quote_free`); every other
  client, and every non-Windows build, is byte-identical. Not witnessed yet: the built command has not been run
  in Antigravity.
- **Antigravity on Windows: `chock sync` writes quote-free hook commands too, following the plugin's rule.**
  The repo route's double-quoted git alias reaches cmd.exe the same way the plugin's did, so on Windows, for a
  client whose store data says `windows_hook_command: quote_free`, sync now writes each command in
  `.agents/hooks.json` as `git -c alias.chock-hook=!<refusal> chock-hook <runtime> <args>` with no quote or
  space in any argument; the missing-launcher refusal (exit 2) is kept, and an argument that cannot be carried
  bare is refused. `.chock/compiled` is unchanged; every other client and every non-Windows sync is
  byte-identical. A committed `.agents/hooks.json` synced on Windows is the Windows form. Not witnessed yet.
- **goose's guard note and Antigravity's posture render their witness clause from the ledger.** goose's note
  now cites its witness row and says goose runs every hook with `sh -c`, so sh (Git for Windows' sh on Windows)
  must be on PATH, else every tool call is denied (org-plan `witness/results/witness-goose-2026-10-18.md`).
  Antigravity's posture says "not witnessed by chock" until its ledger row lands.
- **Per-policy on/off inside the agent (builder v2, 2.1b).** Every merged plugin `chock install --selection`
  builds now checks `.chock/guardrails.json` (repo scope, committed) or `~/.chock/guardrails.json` (user
  scope, where the repository has none) before each member judges, honouring it only while it matches the
  record `chock bundle` keeps (below):
  `{"version": 1, "bundles": {"<bundle.name>": {"<policy-id>": "on"|"off"}}}`, schema in
  `guardrails.schema.json`. An absent entry is on; on and off only. A file that is unreadable or invalid
  switches nothing off and prints a one-line warning. A member switched off answers the client's own
  allow and writes one line to `.chock/log/gate-events.jsonl` beside the governing file.
- **`chock bundle on|off <policy-id> [--bundle <name>] [--scope repo|user]` and `chock bundle status`** are the
  file's only writers and its reader. `status` lists every chock bundle installed in a client's default
  folder with each member's state and label. Every merged plugin also carries a "customize guardrails"
  skill that shows the members and prints the command for a person to run; it never writes the file.
- **Built-in self-protection, not switchable:** every merged plugin refuses an agent's write to either
  toggle file (shell guard, best effort, and an Edit/Write gate; case, `//`, `..`, backslashes and links
  folded) and an agent's own `chock bundle on|off` or `status --adopt`. Reads pass.
- **Turn-end check of the toggle files:** `chock bundle on|off` records each file's sha256 in
  `.chock/state/guardrails.sha256` beside it. Every merged plugin's Stop hook refuses a turn's end, in the
  client's own words and with the usual re-entry cap, while a toggle file in scope (repo or user) differs from
  that record: changed, deleted, or never recorded. That catches a write the best-effort shell guard missed,
  including on Copilot and Devin, which judge no write tool. The hook-time lookup honours a toggle file only
  while it matches that record; otherwise every guardrail stays on, with a one-line warning, so a file an agent
  wrote by any trick switches nothing off.
- **`chock sync` records a committed `.chock/guardrails.json` only when it is byte-identical to the remote
  default branch** (`origin/HEAD`, else `origin/main`), so a teammate's fresh clone honours the reviewed file
  once synced, and prints its on/off summary. A local commit that is not on the remote is never recorded: a
  person reviews it and runs `chock bundle status --adopt`, which the built-in guard refuses from an agent.
- **`chock check --only baseline` reports a member switched off in `.chock/guardrails.json` against the
  base branch, or the committed file deleted, as a loosening.**
- **Hardening: a catalog URL is never read as a path in the working directory.** A source spelled as a URL
  or `user@host:path` is always fetched from the remote, and its published-branch checks always run, even
  when a directory of the same shape exists under the current directory. A local catalog is a path.
- **`chock sync --ci` pins the engine in the generated workflow.** It used to install
  `git+https://github.com/open-coder-ai/chock` with no ref, so an adopter's CI ran whatever chock
  `main` held. It now installs the exact commit that generated the file (the same commit the install
  marker records). When no commit is known (a PyPI install), it pins the installed version from PyPI
  and says so in a comment. Re-run `chock sync --ci` to move the pin.
- **Claude Code's plugin is witnessed.** In Claude Code 2.1.283 on Windows, the chock plugin refused
  `block-no-verify` at `PreToolUse:Bash` and `pin-github-actions` at the `PreToolUse:Write`, before either ran
  (org-plan `witness/results/witness-claude-code-2026-10-12.md`). The ledger row is for the plugin-hook surface
  only: the repo-hook route and the Stop (turn-end) refusal were not witnessed.
- **`chock sync`'s "Untested" now means no live run of chock's repo hooks in this client.** A plugin witness covers
  `chock install`, not the hooks sync wires, so sync no longer counts one. Sync now calls claude_code, codex_cli
  and cursor Untested; vscode_copilot, witnessed on agent-hooks, is not.
- **`chock new` and `chock check` agree with what they print.** `chock new` now prints two
  next steps, `python -m chock sync --repo <root>` then `python -m chock check --repo <root>`
  (no `&&`, which Windows PowerShell 5.1 lacks); the old `chock check <root>` exited 2
  (`check` takes `--repo`). `chock check` ends with one line,
  `== result: PASS` or `== result: FAIL (exit <n>; see the FAIL above)`, so a failing section is no longer
  followed by a later section's `[PASS]` as the last word; the exit code is unchanged.
- **The `content_regex` template no longer flags itself.** Its gate message said the marker
  it refuses, and INDEX.md quotes the message, so committing a fresh scaffold was blocked by
  its own policy. The message now spells the marker `DO-NOT-COMMIT`, which the pattern does not
  match.
- **Codex is witnessed: `chock install --selection --client codex` no longer warns "Untested".** An install in
  Codex CLI 0.157.1 on Windows was witnessed (guard, write gate, turn-end gate, self-protection and per-policy
  on/off), so the `client` warning that chock has not witnessed an install now names only Copilot, Cursor and
  Devin. Codex still warns that its plugin hooks stay advisory until trusted in `/hooks`.
- **Copilot's plugin is witnessed.** In GitHub Copilot CLI 1.0.94 on Windows, the chock plugin refused
  `pin-github-actions` on a workflow `create` and `chock-guardrails-protect` on a shell write to
  `.chock/guardrails.json`, both at `preToolUse`, before either landed (org-plan
  `witness/results/witness-copilot-2026-10-11.md`). The ledger row is keyed `copilot`, agentseam's id for the plugin
  bundle format, and covers the plugin-hook surface in Copilot CLI only: VS Code agent mode, a toggle-file write through
  the edit tool and a delete-only `apply_patch` were not covered. `chock install --client copilot` prints the same
  warnings as before.
- **Copilot and Devin are witnessed: `chock install --selection --client copilot|devin` no longer warns "Untested".**
  Installs in GitHub Copilot CLI and Devin CLI on Windows were witnessed (org-plan
  `witness/results/witness-copilot-2026-10-08.md` and `witness/results/witness-devin-2026-10-08.md`: guard, turn-end
  gate, self-protection and per-policy on/off), so the "Untested" `client` warning now names only Cursor. Both still
  warn that a gate judges what a turn wrote only at turn end, and Devin that its hooks fail open.
- **Devin's install steps say Windows needs Developer Mode.** `devin plugins install --local` creates a symbolic link,
  so on Windows it needs Developer Mode or an elevated shell; without either it fails with "os error 1314: A required
  privilege is not held by the client".
- **`chock bundle status --adopt` refuses an invalid toggle file.** It used to record a file such as `{}` as it was,
  leaving `chock bundle on|off` refusing it with no way out but deleting it. Adopt now exits non-zero, records nothing
  and names the reset: `chock bundle status --adopt --reset` rewrites each invalid toggle file in scope as a valid
  all-on file and records it. A reset never switches anything off, leaves valid files as they are and never removes a
  folder. `chock bundle on|off` on an invalid file names the same command.
- **Copilot CLI: the write gate and the toggle-file guard now judge `create` and `apply_patch` before the write.**
  Copilot runs a plugin's `PreToolUse` hook on `Write|Edit` for its `create`, `edit`, `str_replace_editor` and
  `apply_patch` tools, but passes the tool's own arguments: `create` carries `file_text`, and `apply_patch`
  carries the patch as the bare `tool_input` string (or under `input`/`patch`). The runtime read neither, so in
  the Copilot witness run (2026-10-08) an unpinned workflow and a write of `{}` to `.chock/guardrails.json`
  landed and were refused only at turn end. Both are now read, and the turn-end check stays. `edit`
  (`old_str`/`new_str`) was already judged. An `apply_patch` that deletes a file is still not refused at
  write time; a deletion that loosens a toggle is refused at turn end. Copilot keeps its "turn end only" label
  until a witness re-run.
- **Copilot's label says the write is judged before it lands.** Copilot CLI 1.0.94 on Windows refused an
  unpinned workflow `create` at `preToolUse`, and nothing landed (org-plan
  `witness/results/witness-copilot-2026-10-11.md`). `chock install --client copilot` now reads "blocks on an
  agent's file writes and at turn end", and a client note says VS Code agent mode's write path is unmeasured.
- **Fix: Cursor's write gate on Windows judges the write inside its workspace.** Cursor sends no `cwd` and
  spells its root `/C:/...`; the gate now takes the repository root from `workspace_roots` (the one holding
  the written path), so a Write under `.github/workflows/` is judged instead of passing as outside the repository.
  The guardrails wrapper now refuses (exit 2, with the reason) when it fails before the adapter answers.
- **Cursor is witnessed: `chock install --selection --client cursor` no longer warns "Untested".** On Windows,
  Cursor refused `block-no-verify` at `beforeShellExecution` and `pin-github-actions` at the `preToolUse` write
  (org-plan `witness/results/witness-cursor-2026-10-11.md`). The `client` warning that chock has not witnessed
  an install now names no client. Cursor's admin-setting warning stays.
- **The decision log is hash-chained.** Every line on every route carries `seq` and `prev`, the
  sha256 of the line before it; the first line after a rotation names the rotated file's last.
  Writers take the log's lock, so hooks running at once never fork the chain; a line that cannot be
  chained is still written, marked `unchained`, and no verdict changes. `chock status --verify-log`
  reports the first break (file, line, expected and found) and exits 1; `--head <seq>:<sha256>`
  confirms a head kept earlier. `chock witness export` carries each log's head (`chain`, an
  additive optional key; the format stays `chock-witness-export/1`), and a person's
  git-hook overrides without the approver. It shows tampering to someone who kept a head; it does not
  stop a local admin from rewriting the whole file.
  An intact chain needs every runtime regenerated (`chock sync`); until then, an older runtime's line
  after the chain began is reported as an `unchained` break.
- **An allowed tool call is one decision-log line, not one per policy hook.** At `info`, however many
  policy hooks judge a call, its plain allow is written once, at once, by its first hook, and names no
  policy (`debug` still writes every hook's line). `chock status` counts allowed calls in total
  (`allowed_calls`), never per policy; per-policy columns show blocks, asks, warns and overrides. With no
  client call id, identical calls in the same second are one line. Every block, ask, warn, fault and
  override keeps its own line per policy. The `target` fingerprint is
  tighter: a Windows drive or UNC path on macOS or Linux is hashed as outside the repository; a shell
  program is named only when it is a common command or a plain word with no folder, digit, quote or
  redirect, else `-`; an MCP `server/tool` is redacted and cut to 128 characters; `client_type` keeps only
  `[a-z0-9_-]`, at most 32; and a path that is not UTF-8 no longer drops its line. `chock doctor` now warns
  at `info` when sessions start but no hook fires. The fingerprints are unsalted, so anyone holding the
  log can confirm a guess; docs/decision-log.md says so.
- **The decision log now says who did what on every line.** Each line carries `actor` (`agent:<client>`
  or `person`, by the agent rule a commit is judged by), the client's `session_id`, and on a tool call a
  `target` fingerprint, never content: a repository-relative path, `outside:sha256:<hex>` for a path
  outside the repository, `<program> sha256:<hex of the whole command>` for a shell command (no argument
  is ever written), or `<server>/<tool>` for an MCP call. Every allowed tool call is now logged at the
  default `info` level as one such fingerprint line, so the log can answer "what did the agent touch"; it
  was debug-only before. Redaction still runs first, files stay owner-only, and nothing leaves the machine.
- **A refusal says why, and `--selection` takes a quoted code.** A hook deny now reads `Blocked by chock policy:
  <policy>: <the guard's own line>` (for example `BLOCKED: destructive rm command targeting '.git' is not allowed
  without approval.`), the way an ask already carried its reason; exit codes and each client's JSON are unchanged.
  `chock install --selection` strips one surrounding pair of single or double quotes before decoding, because
  cmd.exe passes them through, and a code that still fails to decode says so.
- **Devin is witnessed through its plugin: the Devin plugin's posture now says "witnessed blocking on Devin CLI
  3000.11.3 (local session), Windows, 2026-10-08" instead of "not witnessed by chock".** A chock plugin installed with
  `devin plugins install --local` refused `git commit --no-verify` and an agent's `chock bundle off` before either ran;
  `pin-github-actions` let the write through and refused only at turn end; self-protection held (org-plan
  `witness/results/witness-devin-2026-10-08.md`). The ledger row is for the plugin-hook surface only: the repo-hook
  route was not witnessed, so `chock sync` still prints "Untested" for devin.
- **Security: engine hardening, round 2.** Path handling and the person-only checks are stricter.
  - The write gate, the turn-end check and the MCP gateway judge the same canonical spellings of a path.
  - Every kind of file change, deletions and moves included, reaches the gates that judge paths.
  - A policy's path gate also covers that policy's own folders.
  - A plugin gate judges from the repository top level, and the turn-end read of the worktree is bounded to regular files.
  - A guardrails member is off in a repository only when the committed toggle file says so.
  - `--check` opens a person-only command to an agent only where the command defines it.
- **Hardening: `chock eval export` writes only under `--out`.** A policy whose manifest `id` is not a valid
  policy id (`^[a-z][a-z0-9-]{2,63}$`) is reported as an error and exports nothing.
- Hardening: the frontier-standard fetch refuses a redirect to a non-https target and checks the final
  URL's scheme before reading.
- **Added and removed lines are read from the diff's structure, not by prefix.** The vendored gate runtime
  dropped every added line whose text began with `++` (and every removed line beginning with `--`) as if it
  were a file header, and `str.splitlines` cut a line at a form feed or Unicode separator so its tail lost
  its `+`; blocked content on such a line was allowed. File headers are now read only before a file's first
  hunk, hunk lines are classified by their first character and bounded by the hunk's counts, and a diff that
  git cannot produce or that does not parse refuses (exit 2). The diff is read without colour, external diff
  drivers or textconv. `chock review require` and the gate-log check list paths with `-z`, so a name with a
  space, a newline or non-ASCII is matched verbatim.
- **`chock status --only log --format md` escapes `@` and `!`** in every cell, as the runtime's own report does, so a
  logged value pasted into GitHub cannot mention a user or team or open an image.
- **The write gate reads an `apply_patch` text the way Codex does, so nothing the patch writes escapes it.**
  The patch reader cut the text at the first `*** End Patch` anywhere, even inside an added line, so the rest
  went unjudged. It matched headers without Codex's whitespace trimming: an indented `*** Add File:` after a
  delete or an add was not seen, so its file was judged under the wrong path or not at all. It placed hunks
  only by exact or trailing-space match, so a hunk Codex places by trimmed or ASCII-punctuation match left
  the file unjudged. It also read paths from the repository root rather than the agent's working directory,
  and read each file from disk even when an earlier file in the same patch had already written it. Blocked
  content on any of these paths was allowed (measured with Codex CLI 0.162.1's `apply_patch`: 12 payloads
  that Codex writes were allowed; all are now refused). The reader now ports Codex's own parser and hunk
  placement. A patch Codex would not parse is refused rather than guessed at.
- **A gate pattern cannot hang a commit or fail a hook open.** A `content_regex` or `test_integrity`
  pattern a backtracking engine can run in exponential time (`^(a+)+$` on a 60-character line) used to
  hang `git commit` on every platform, burn the client's hook timeout in the agent (which fails open) and
  wedge `chock check --history` on Windows. Now every gate pattern runs in a child interpreter the engine
  kills at a deadline (`PATTERN_SECONDS`, 10 s per judgement), on every platform: the git hook exits 2
  naming the gate, the write and tool_call paths refuse naming it, and the history scan errors naming it.
  `chock validate` and the compile step also refuse, naming the param and the pattern, a pattern whose
  nested repeats can run into each other (a linear-time check; overlapping alternation is left to the
  deadline). The vendored runtimes under `.chock/bin` are regenerated; `chock sync` rewrites them.
- **Security: the gate names no path when its compiled file cannot be read.** The message now carries the exception type, not the path or the raw error text; the gate still exits 2.
- **A changed file is judged under its own name, however git would quote it.** The vendored gate runtime lists
  changed paths with `git diff -z` and keeps each name verbatim. A staged file whose name held ESC, a newline
  or a leading space was C-quoted or stripped, could not be read back, and was allowed unjudged. A listing git
  cannot produce, or one that is not NUL-terminated UTF-8, now refuses (exit 2) instead of judging an empty
  change. Paths reach git as literal pathspecs, never globs.
- **`chock gateway` writes the decision log.** Every judged `tools/call` gets a line in
  `<repo>/.chock/log/gate-events.jsonl` with the fields every hook writes: one `allow` line per
  forwarded call (no policy), one `block` line per refusing policy (`gate-block`, `gate-ask`, or
  `fault` for a gate that cannot run), `target` `<server>/<tool>` redacted and capped at 128
  characters, and never the call's arguments. A gate that raises now refuses the call (`fault`)
  instead of stopping the gateway. A log that cannot be written changes no verdict.
- **`chock gateway` honours `chock stop`.** While a stop reaches the MCP client, every `tools/call`
  is refused with `stopped: <reason>` and logged (`block`, reason `stopped`, policy `chock-stop`);
  `initialize` and `tools/list` still pass. A stop file that cannot be read refuses.
- **goose's plugin is witnessed: `chock install --selection --client goose` no longer warns "Untested" or asks for
  evidence.** In goose 1.55.0 on Windows 11, chock's plugin refused `block-no-verify` on a `git commit --no-verify`
  shell command before it ran and `pin-github-actions` on a workflow write at the write, while `git status` ran
  (org-plan `witness/results/witness-goose-2026-10-18.md`). That held only with Git for Windows' `sh` on PATH: goose
  runs every hook with `sh -c`, and without `sh` it denied every tool call (`on_failure: block`). The goose install
  output now warns about this on Windows.
- **`chock install --client grok` no longer asks for evidence.** Grok's plugin is witnessed (org-plan
  `witness/results/witness-grok-2026-10-17.md` and `witness-grok-claude-plugin-2026-10-17.md`), so the "Evidence
  wanted ... agentseam#188" warning is gone, as for Codex, Cursor, Copilot and Devin. The fail-open warning stays.
- **Grok's plugin is witnessed: `chock install --selection --client grok` no longer warns "Untested".** In Grok Build
  1.0.62 on Windows 11, a chock plugin installed with `grok plugin install --trust` (no hook trust prompt) and enabled
  under Grok's generated name refused `block-no-verify` on a `git commit --no-verify` shell command before it ran
  (org-plan `witness/results/witness-grok-2026-10-17.md`). The ledger row is keyed `grok` and covers the guard only:
  `pin-github-actions` is advisory on Grok and the workflow write landed, as labelled, so no gate refusal is claimed.
  Grok still warns that its hooks fail open, and the agentseam evidence issue stays linked.
- **Guards learn whether the client can prompt (`CHOCK_CAN_ASK`).** A guard run by a vendored hook
  runtime now sees `CHOCK_CAN_ASK=1` when the event that fired turns an ask (exit 3) into a prompt, and
  `0` when it turns it into a block or the runtime cannot name the event: 1 at Claude Code, Copilot and
  Gemini CLI pre-tool and Cursor `beforeShellExecution`; 0 at Cursor `preToolUse`, Codex, Devin, Grok,
  Tabnine and Windsurf. It is unset everywhere else (eval replay, direct calls) and never inherited from
  the caller's environment; a guard treats unset as "can ask". Opt-in: no guard reads it yet, so no
  verdict changes.
- **A guard's exit-1 refusal stays a deny when it echoes command text:** a crash is now recognised only from the
  interpreter's own opening line (a traceback, a `File "...", line N` syntax error, bash's `<script>: line N: syntax
  error`) or from no output, never from words elsewhere in the output. Changes the vendored runtime: a person runs
  `chock sync` to render it.
- **Hardening: the bash probe takes the guard path as an argument.** `find_bash` no longer builds the guard's path
  into the shell string it runs, so a path holding shell syntax is probed as plain text.
- **Hardening: a protected path is protected in any letter case on macOS and Windows.** The write gate, the MCP
  gateway's path check and the outside-repository globs now match forbidden-path patterns and scope globs
  without regard to case on those platforms, so a protected file that does not exist yet is covered as well.
- **Hardening: the rendered runtime no longer depends on the Python patch release.** Python 3.12.0 to 3.12.x
  `ast.unparse` writes same-quote nested f-strings that are a SyntaxError on 3.11; the renderer now lowers any
  f-string holding a string literal to plain `''.join([...])` source, so the runtime is byte-identical and
  parses on 3.11 whichever supported interpreter renders it.
- **Hardening: an `off` in `.chock/guardrails.json` or `~/.chock/guardrails.json` is honoured only by a session that
  started after that file's record last changed.** A merged plugin binds each session, by the session id the session
  log keeps (else the conversation id), to the toggle files and records it first sees; if one changes during the
  session, every member stays on for the rest of it with a one-line warning, and the change applies from the next
  session. Where the client documents a session-start event, the plugin's session-start hook binds the session and
  lists every member that is off, by scope; a compaction does not rebind. The Stop-time check also refuses a turn's
  end while a file changed during the session switches a member off. A client that sends no session id honours an
  `off` only after a session start. The built-in protect member stays non-toggleable. docs/custom-policies.md and the
  "customize guardrails" skill state that a toggle is not a security boundary against an agent running as the person.
  The built-in protection also refuses an agent's write to a session's binding (`guardrails-session-*.json` under
  `.chock/state/`), by shell or Edit/Write.
- **Hardening: a hook command refuses a word a shell would read.** `hook_command` accepts plain words and
  double-quoted paths without `"`, `$`, a backtick, a backslash or a line break; any other word raises
  instead of being joined into the command line.
- **The engine's time limits now always fire before the client's hook timeout, on every hook path.** A client's
  hook timeout fails OPEN (the command runs); chock's own limits ask a person or deny. One budget,
  `ENGINE_BUDGET_SECONDS` (30 s), is now shared by the guard, the write gate, tool-call scripts and script gates,
  and one hook invocation spends it once: the bash probes, `git status` and the gate runner each get what is
  left, where a turn's end could take 30 s of `git status` then 30 s of gate (60 s) against a 45 s client
  timeout. A `git status` that does not finish at Stop now refuses with a reason on stderr, instead of reading as
  a clean worktree and allowing. The emitted timeout is the budget plus a 15 s start-up margin (45 s), in each
  client's own unit, and now also reaches the in-agent entries of Antigravity, Codex, Devin, Gemini CLI (45000 ms),
  Grok and Tabnine (45000 ms), which carried no key and ran on the client's default (Grok 5 s, Antigravity 30 s,
  Gemini 60 s, Codex 600 s). Windsurf's documented hook entry has no timeout field, so it still runs on its own
  undocumented default. Plugin packages (Claude Code, Codex, Copilot, Cursor, Devin) always carried the key. Run
  `chock sync` to rewrite installed hook configs.
  A `git status` that fails for any other reason at Stop (exit 128 "dubious ownership", git missing from PATH) now
  refuses with that reason too, where it used to read as a clean worktree and allow; only "not a git repository"
  still reads as empty. Timeout messages now report the time the call was actually allowed, not the full budget.
- **`chock incident`** prints an ordered, redacted timeline of the local decision log for a window
  (`--since`, `--until`, both routes, rotated files included): sessions, actors, policies fired,
  verdicts, target fingerprints, stops, resumes and overrides, with each hash-chain break and
  unreadable line shown in place and a per-log chain line. Plain allowed calls are counted per
  session. `--format text|md|json`; text and Markdown are terminal-inert. The approver's email is
  shown locally; `--share` leaves out `approver` and `who`. It is evidence for a report, never a report,
  and sends nothing.
- **A finding can no longer drive the terminal or the CI log through the gate's own output.** The vendored gate
  runtime's commit-time and ask refusals on stderr, its `::error`/`::warning` workflow commands and its step
  summary now apply the same rule as `chock.display.inert`: ANSI/OSC escapes (OSC 8 links, OSC 52 clipboard),
  BEL, C0/C1 controls, lone surrogates, line and paragraph separators, bidi overrides and isolates and invisible
  format characters are shown as visible escapes (ESC as `\x1b`), and a newline inside a path or finding shows
  as `\n` instead of starting a forged line. A script's own multi-line message keeps its lines; workflow-command
  data still encodes `%`, CR and LF. Verdicts, exit codes and the decision log are unchanged.
- **A logged string can no longer drive the terminal or fake a record.** `chock status --only log` (text, `--by`,
  `--format md`), `chock status --summary`, `chock doctor`, `chock witness export`'s printed lines, `chock check
  --history` paths and SARIF message text now pass every logged or repo-derived string through one sanitiser,
  `chock.display.inert`: ANSI/OSC escapes (OSC 8 links, OSC 52 clipboard), BEL, backspace, CR, C1 controls, bidi
  overrides and invisible format characters are shown as visible escapes (`\x1b`, `\u202e`), and a newline inside
  a value shows as `\n` instead of starting a forged line. Other languages pass unchanged. The log itself is not
  changed; `--follow` and `--json` stay JSON.
- **`chock install` offers the Claude Code plugin where another agent was witnessed running it.**
  `chock install --client <agent>` prints an "Also works: the Claude Code plugin" block, with that agent's
  steps for the `--client claude-code` build, only where agentseam's `loads_claude_plugins` records a
  witnessed refusal: Grok and Codex (guard and gate refused), Copilot CLI (marketplace route), VS Code
  (Chat panel only) and Devin (turn end only; its own chock plugin is the better install).
  `--client claude-code` lists those agents. Cursor is never offered: its third-party import called the
  hooks but nothing was refused. Each block warns against installing both builds (double checks), that
  such events are logged as `claude_code`, and, for Copilot, how to remove the `chock-local` marketplace
  name chock's Copilot build already registered. agentseam is pinned to main 683f95b.
- **`chock install --client openhands` (untested in OpenHands).** OpenHands gets `.plugin/plugin.json`
  plus `hooks/hooks.json`, staged in `~/.chock/marketplace/openhands/` for `openhands --plugin <path>`;
  OpenHands documents no plugin-root variable, so its hook commands name the folder by absolute path.
  chock's Claude package is not reused for OpenHands: its matchers never match OpenHands' `terminal` or
  `file_editor` and its runtime lets an OpenHands `rm -rf /` through (measured in
  `tests/test_plugin_install_targets_openhands.py`). Its warnings link its agentseam evidence issue.
  `chock plugin build --format openhands` builds the same package per policy.
- **An installed Antigravity `plugin.json` no longer carries `keywords`.** The per-member manifest
  `chock install` writes added an empty `keywords` list to every client's manifest, which Antigravity's
  closed manifest schema refuses; it is now kept only where the client's manifest has one.
- **`chock install --client goose|grok|antigravity` (untested in each client).** goose gets a manifest-less
  user plugin in `~/.agents/plugins/<name>/` with `hooks/hooks.json` and `on_failure: block` on every entry;
  grok gets a manifest-less plugin staged in `~/.chock/marketplace/grok/` for `grok plugin install <path>
  --trust`, and the install prints the enable step instead of editing grok's config; Antigravity gets
  `plugin.json` (`name`, `description`) plus `hooks.json` for `agy plugin install <path>`. Antigravity
  documents no plugin-root variable, so its hook commands name the installed folder by absolute path. The
  hook documents are agentseam's rendering; the folder layouts are chock's own record, with the vendor
  pages they were read from (`src/chock/plugin/data/stores/`), until agentseam's packaging data covers
  these agents. Labels come from agentseam's tier table, an ask gate is labelled not enforced where the
  client cannot prompt, and each client's warnings link its agentseam "evidence wanted" issue.
  `chock plugin build --format goose|grok|antigravity` builds the same packages per policy.
- **An unreadable Stop payload is refused in Antigravity's Stop grammar.** Antigravity names no event, so
  the refusal was rendered in the pre-tool grammar (`deny`), which an Antigravity Stop reads as allow. The
  runtime now answers an unreadable Stop with `continue`, from the vendor's required Stop field
  (`src/chock/data/shape_events.json`), kept only when agentseam parses it as a Stop. This also covers
  `chock sync`'s Antigravity Stop gate.
- **The guardrails toggle lookup reads goose's `working_dir` and Antigravity's `workspacePaths`.** It read
  only `cwd` and `workspace_roots`, so in those clients it looked from the hook's own working directory.
- **`chock install --client kimi-code|factory-droid` (untested in each client).** Kimi Code gets
  `kimi.plugin.json` (`name`, `version`, `description`, `skills: ./skills/`) whose `hooks` array carries
  the hook rules, staged in `~/.chock/marketplace/kimi-code/`; Kimi installs plugins from its TUI only, so
  chock prints the `/plugins install <path>` and `/reload` steps and runs nothing. Its hooks reach the
  scripts by `${KIMI_PLUGIN_ROOT}`, the variable the vendor documents, and carry chock's 45 s `timeout`
  (Kimi's default is 30 s, below the engine's own budget). Factory Droid gets `.factory-plugin/plugin.json`
  plus `hooks/hooks.json` (`${DROID_PLUGIN_ROOT}`), wrapped in a local marketplace
  `~/.chock/marketplace/factory-droid/chock-local/` with `.factory-plugin/marketplace.json`, for
  `droid plugin marketplace add <path>` then `droid plugin install <plugin>@chock-local --scope project`
  (run with `--apply` where `droid` is on PATH). Nothing is published. Labels come from agentseam's tier
  table: an ask is not enforced in either client. Each client's warnings link its agentseam evidence
  issue (#135, #184). `chock plugin build --format kimi|droid` builds the same packages per policy.
- **`chock install` builds your own policies beside catalog ones (`from: local`).** Install contains each path in
  the selection file's folder (no `..`, no symbolic links, text files only), hashes a snapshot, checks a pinned
  `sha256`, runs `chock check --only validate`, prints every file with its id, hash and the label "custom, not
  reviewed", and asks. The evals run only after you accept, because they execute the policy's code. Without a
  terminal, `--trust-local <id>=<sha256>` accepts exactly that hash; there is no `--yes`. The install marker is
  versioned (engine version and commit, accepted local hashes): an unchanged hash prints one line, a changed one
  asks again. Custom members are labelled "custom, not reviewed" in install's output, `chock bundle status` and the
  "customize guardrails" skill. The built-in self-protection in every merged plugin refuses an agent's
  `chock install --trust-local` (any spelling) and its write to an install marker (`chock.selection.json`), so an
  agent cannot accept its own code; `--trust-local` takes no abbreviation.
- **`chock new policy <id> --kind {content_regex,guard,script,rule,skill}`** writes a template that validates and
  passes its own evals; outside a catalog the id gains `my-`.
- **SEC-5's own remedy now validates.** `ambient_override: true` with an `ambient_override_reason` is in the
  manifest schema, so a sandbox-tier rule passes without claiming review.
- **`chock install --marketplace-name <name>` names the build's local marketplace.** Without it nothing changes
  (`chock-local`). A team's own build, for example `--marketplace-name acme-chock`, installs as
  `chock-guardrails@acme-chock` beside a personal `chock-guardrails@chock-local`, so adding the team folder no longer
  re-points the shared `chock-local` registration and every plugin installed from it. The marketplace file, the next
  steps, `--apply`, the removal steps and the Copilot CLI "already registered" note all use the chosen name. The name
  is lowercase letters, digits and single hyphens (at most 64); anything else is refused, and so is rebuilding a
  folder under a different name than it was built with.
- **`chock install` prints "To remove it:" after the install steps.** The agent's own plugin removal, then deleting the
  build folder (`chock bundle status` lists a build for as long as its folder exists), then the shared `chock-local`
  marketplace, only when no other chock build for that agent is still installed. Codex, Antigravity and Kimi Code print
  none yet: their remove command is not confirmed. `chock bundle status` still reads the build folders only; it cannot
  tell that an agent has uninstalled a build.
- **`chock install --selection` builds for any of the five agents: selection schema 2 and `--client`.**
  `selection.schema.json` now defines schema 2: `client` (claude-code, cursor, codex, copilot, devin),
  `bundle: {name (default chock-guardrails), version}`, and entries `{from: catalog, id, version, sha256}` or
  `{from: local, id, path, sha256?, version?}` (id must start `my-`, the prefix reserved for custom policies;
  path relative to the selection file, with no `..`, backslash, drive letter or leading `/`). A local entry is valid
  in the schema but refused at install as not yet supported.
  Schema 1 is still read and is mapped to schema 2 (bundle `chock-guardrails` 1.0.0, same version digest).
  `--client` overrides the selection's client. Each client has its own default folder
  (`~/.chock/marketplace/<client>`; Cursor `~/.cursor/plugins/local/<bundle.name>`), its own layout
  (a marketplace for Claude Code, Copilot and Codex; a plugin folder for Cursor and Devin), its own index (Codex:
  `.agents/plugins/marketplace.json`), its own steps (`--apply` runs only the client's commands, only when its
  binary is on PATH, and never edits a client's settings), label qualifiers (Codex: until its hooks are trusted;
  Devin: best-effort, fails open; Copilot and Devin: a gate judges at turn end only) and `client` warnings. Only
  Claude Code has been witnessed; the others are labelled untested. The plugin's name is `bundle.name` and its
  version `<bundle.version>+<digest12>`, so several bundles coexist per client, a second client never replaces
  the first, and install warns when a picked policy is already in another chock plugin for that client.
- **Breaking: the `bundles.yaml` route is retired.** `chock plugin build` no longer reads `bundles.yaml` or
  takes `--bundles`, writes no `chock-bundles.json`, and Claude bundles are no longer a `dependencies`
  meta-plugin: a bundle is a selection, built as one merged plugin by `chock install --selection`. Per-policy
  `chock plugin build` output is unchanged; a previously built bundle directory under `--out-dir` is now stale.
- **`chock install --selection` builds a chock.sh selection into one Claude Code plugin.** It takes a
  `chock.selection.yaml`, a URL whose `#s=` fragment carries the selection, or the bare code, checks it against
  the new `selection.schema.json` (schema 1, `client: claude-code` only), fetches the catalog at the pinned
  40-hex commit with `chock add`'s fetch code, and refuses a policy whose id is missing, whose version differs
  from `registry.yaml`, or whose sha256 differs (the `chock add --verify-sha` hash). The policies are merged into
  one plugin, `chock-guardrails`, in a local marketplace (`~/.chock/marketplace`, or `--dest`). It labels each
  policy on its own (what it does, and blocks, asks, warns or advisory on Claude Code; no aggregate grade, and
  the plugin's description carries none either), prints the selection warnings (twins, duplicates,
  allowlist-first policies, observe and advisory policies; data in `chock/install/data/warnings.json`) and the
  two `claude plugin` commands; `--apply` runs them. A re-run rebuilds beside the old directory and swaps it in.
- **Security: a selection cannot choose where its code comes from.** `chock install` refuses a
  `catalog.source` other than the official chock-catalog unless the user passes `--allow-source <exact source>`,
  and refuses a `catalog.ref` that is not on the source's `main` branch (a commit served only by a fork). The
  source and ref are printed before anything is fetched.
- **Installed content is what `verify` says it is.** `chock add` and `chock verify` refuse a pack that
  ships `__pycache__` or `.pyc`/`.pyo` (build artifacts, never catalog content), and policy scripts now
  run with `PYTHONDONTWRITEBYTECODE=1`, so running a gate no longer leaves bytecode in the pack. Each
  vendored runtime entry now hashes the shared runtime's bytes before executing them and compares that to
  its pin, instead of trusting a digest the file declares about itself. The agent-event runner exits 2 on
  stdin that is not UTF-8 instead of judging text with replacement characters. Run `chock sync` to
  refresh `.chock/bin`.
- **Hardening: the remaining hook installers write through no link.** The generic, owned-file and session-start
  installers now refuse a symlink or non-regular file anywhere on a hook config's path, as the Claude and Cursor
  installer already did, and replace the file atomically (mode 0600) instead of writing through the path.
- **Decision logging with levels, on both routes.** Every hook now logs one line per decision at a
  level a person sets: `off`, `info` (the default: blocks, asks, warns, guard faults and overrides)
  or `debug` (every call, allows included, plus a redacted, capped trace; never file contents).
  Allows are no longer written at `info`. The plugin route (`chock install`), which logged nowhere,
  writes one file per client, `~/.chock/log/<agent>/events.jsonl`, shared by every plugin there (each
  line names its `plugin`; single-append lines, rotation under a lock); the sync route keeps
  `.chock/log/gate-events.jsonl`.
  Level and rotation size (`max_bytes`, default 1 MiB, 64 KiB to 1 GiB) come from `CHOCK_LOG_LEVEL`,
  then `.chock/chock-log.json`, then `~/.chock/chock-log.json`; `CHOCK_GATE_LOG=0` is a deprecated
  alias for `off`. Every bundle refuses an agent's write to either settings file. `chock status --only log`
  reads both routes and adds `--route`, `--level`, `--verdict`, `--plugin` and `--follow`. See
  [Decision log](docs/decision-log.md).
- **`chock marketplace build` writes `llms.txt` and `.github/ISSUE_TEMPLATE/config.yml`.** A plugin
  repo is rebuilt from chock-catalog, so an issue filed there cannot be fixed there and it had no
  machine-readable summary. The build now emits an `llms.txt` (one line per published plugin, its
  posture in this client and its catalog page) and an issue config that disables blank issues and
  routes policy issues to chock-catalog, build bugs to chock and vulnerabilities to chock's private
  advisory route. `--check` reports either file missing or hand-edited. The devin tree's file says
  best-effort, never enforces.
- **`chock doctor` and a session-start heartbeat.** `chock doctor [--client X] [--repo .]` checks
  each client's hooks on the sync and plugin routes: the hooks file runs chock's runtime, the
  launcher and a Python 3.11+ are there, the runtime is the one the installed chock builds (and a
  plugin's recorded engine version and commit match), Codex-style trust, the client version
  against agentseam's witnessed ones, and when each hook surface last fired. Each line is PASS,
  WARN, FAIL or INFO with a one-line fix; it reads only, never runs a client and never uses the
  network. Where a client documents a session-start event, `chock sync` and `chock install` now
  wire a heartbeat hook that writes one `session_start` line per session at `info`; it never
  blocks. Clients without one are listed as "no heartbeat available".
- **Decision-log summary and evidence export.** `chock status --summary` reports fires per policy and
  per client, block/ask/warn/fault rates, p50/p95 hook latency with a WARN when p95 is within 25% of
  the client's hook timeout (a timeout fails open), the top guard faults, and heartbeat gaps (hook
  records with no `session_start`, and `session_start` records with no hook record). `chock witness
  export --client <c>` writes that client's records, redacted, to a local file in the shape agentseam
  evidence reports ask for, and prints the client's "evidence wanted" issue; it never uploads. See
  [Decision log](docs/decision-log.md#summary).
- **A repo-scope `off` the guard does not honour is no longer reported as off.** The session-start notice now lists an
  `off` that HEAD's copy of the toggle file does not hold as staying on until that change is committed, as
  `chock bundle status` already did, and `chock bundle off` at repo scope ends with a line saying the change applies
  only once the file is committed and from the next session. User scope is unchanged.
- **The `optimize` skill reads the decision log and witness exports as traces.** Its new
  `scripts/traces.py` (stdlib only) reads `.chock/log` JSONL lines and `chock witness export` files and
  groups misfire candidates per policy: a refusal a person later overrode with `CHOCK_ALLOW`. A stop's
  records (`reason: stopped`, `chock-stop`) and plain allowed calls never count toward a policy, and no
  approver's email is copied out. Malformed input exits 2 with one line naming the file and line.
- **A pack hashes the same on every platform and every checkout.** `compute_pack_hash` orders files by
  their posix-relative name as a string; sorting `Path` objects compared case-insensitively on Windows,
  so a pack holding `LICENSE` beside `hooks/` (catalog `base/java-security`, `base/review-like-a-red-team`)
  hashed differently there and `chock install` refused it. A local `--from <dir>` source with no `--ref`
  is now read as a clone reads it: a git checkout is cloned at its HEAD (uncommitted edits are left
  out and the commit is recorded as `source_commit`), a plain directory is copied with its text files
  normalised to LF. Every git call chock runs for a fetch sets `core.autocrlf=false` and
  `core.eol=lf`, so a clone under Windows' usual `core.autocrlf=true` no longer flips a pack to CRLF.
  The `chock add` unpinned hint names the commit to pin instead of calling it "the default branch".
- **Pack hash v2 (length-prefixed, domain-separated).** file names and contents are length-prefixed under a domain prefix, so a NUL byte in a file can no longer make two packs share a hash. Every writer (`chock.lock`, `chock-market.lock`, `chock add`, local installs) writes v2 and `chock.lock` is `lockfile_version` 2. A v1 hash is still accepted by `--verify-sha`, selection pins, `--trust-local`, `chock.lock` and marketplace locks, but only while no file in the pack holds a NUL byte; catalog provenance (`source_commit`) is kept when the old hash matches under v1. v1 acceptance lasts all of 1.x and ends in 2.0. Run `chock sync` to rewrite a lockfile as v2.
- **A gate's pattern judge says when it is ready:** its child interpreter's start-up (up to 10 s) is no longer
  counted against the 10 s a pattern gets, so a slow start is not reported as a catastrophic pattern. Changes the
  vendored runtime: a person runs `chock sync` to render it.
- Hardening: release and CI builds use the hash-pinned `setuptools` from `requirements/` with
  `--no-build-isolation`; a test fails if a workflow builds or editable-installs with isolation.
- **Hardening: `chock plugin build` in place refuses a symlink under the policy tree.** The build no longer
  writes through a link at any path it generates; it stops with an error naming the link and writes nothing.
- **Fix: a plugin's guard ships everything it imports or reads, and a script gate is never wired as a command guard.** A built guard now carries the whole of its policy's `implementations/` folder (flat helper modules, sub-packages and `data/` tables) beside it, so eight catalog guards no longer crash on every shell command in all five clients' plugins (Claude Code, Cursor and Copilot prompted on each command; Codex and Devin refused each one). A policy whose `<id>.py` is its JSON-in script gate (`hook.gate.kind: script`) no longer gets that file wired as a shell guard. `tests/test_plugin_builds_run.py` builds policies in every client format and runs every built hook on a benign command, write and turn end; set `CHOCK_CATALOG_DIR` to run it over the whole catalog.
- **A plugin package ships a policy's shell guard AND its tool_use gate when the policy has both.**
  A guard used to displace the gate in every store (`claude`, `codex`, `copilot`, `cursor`,
  `devin`), so a plugin-only install of a policy like protect-agent-config refused a shell write to
  a protected path and let an Edit or Write to the same path through, while its description and
  skill called the policy enforced. Each half now ships where the client runs it: one hooks file
  wires the guard (`--guard`) and the gate (`--gate`, plus `--stop` where the turn's end blocks),
  matching what `chock sync` installs in a repo. A gate the client cannot run is neither shipped
  nor claimed. The description states both halves' fail conditions (`Shell guard: ... Write gate:
  ...`), the skill note names both, a bundle member's line and the catalog page count each half,
  and a Stop-only gate beside a guard never reads as judging the write. Two halves that would
  write different bytes to one package path, or disagree on a hooks setting, refuse to package.
  A policy with one half packages byte for byte as before. `chock plugin build --check` reports a
  tree built before this change as stale; rebuild published plugin trees after updating chock.
- **Plugins carry the repo stop's own check.** Every `chock install` bundle and every hook-carrying
  `chock plugin build` package, in every client format (Claude Code, Codex, Copilot, Cursor, Devin, goose,
  Grok, Antigravity, Gemini CLI, OpenHands, Kimi Code, Factory Droid), now runs the runtime with
  `--stop-check` on every tool call, with no matcher and outside a bundle's member toggles, as
  `chock sync` already wires. While `chock stop` reaches the agent, a Read that no installed policy
  matches is refused on the plugin route too. Unstopped, the check allows; each installed package runs
  its own. Advisory-only packages ship no hooks and get none. The plugin repos pick it up at their next
  release.
- **Release: the tag workflow refuses a tag that is off `main` or not `v` + the version.**
  `release.yml`'s guard now also checks that the tagged commit is on `main`. The PyPI job refuses
  unless the build produced exactly that version's sdist and wheel. Each job now declares only
  the permissions it needs (workflow default `{}`). PyPI publishing stays in `release.yml`
  (trusted publisher: workflow `release.yml`, environment `pypi`) with its build-provenance
  attestation.
- **`chock stop` and `chock resume`: a person's stop on agents in one repository.** `chock stop [--agent
  <client>] [--reason ...]` writes .chock/stop.json (scope, reason, who, when); `chock resume` removes it;
  `chock status` shows it on its first line. While it exists, every tool call by an agent in scope is
  refused at Chock's pre-tool hooks, reads included and the Devin hook too, with `stopped: <reason>`, and an
  agent's commit or push is refused at the git hooks; a person's passes. Neither `CHOCK_ALLOW` nor the
  rollout level loosens it, and a file that exists but cannot be read refuses every agent. Each refusal is a
  decision-log line with reason `stopped`; the stop and the resume are logged with who and when. `chock
  init` lists the file in `.gitignore`. Sync wires one matcher-less `--stop-check` hook per client beside chock's
  others, so a stop sees every tool call whatever the policies match. Only a person changes a stop: `chock
  stop` and `chock resume` refuse in a shell with an agent marker. Limits: it reaches only agents whose hooks
  Chock wires (a `chock install` plugin has no stop check); Devin's hook is best-effort and fail-open per the vendor; it refuses the
  next action, ends no running process and revokes no credential. `chock stop` also writes a `0o600` machine
  registry entry under `~/.chock/stops/`: a hook whose client names no project root refuses while any entry is
  in force. Paths are resolved through symlinks and read from anywhere in a call's input; git hooks find the
  stop through `GIT_DIR`, `GIT_WORK_TREE` and the common dir and run only the main checkout's gate.py; a bare
  repository's stop reaches its worktrees; `CHOCK_AGENT_COMMIT=0` clears no agent marker for a stop. `chock
  resume` needs a person at a terminal (stdin and stdout TTYs) who types the repository's name. The hook reads
  each word of a shell command as a path too; it reads no input while no stop is near or registered, and caps
  its read otherwise (past the cap it refuses). Registry entries use the case-folded realpath on macOS and
  Windows. A stop holds against agents in the stopped scope. An agent running unstopped elsewhere on the same machine, with a shell, can remove the stop (for example by deleting the files); the hook and protect-agent-config refuse the common forms, not every one. Installing the git hooks writes `.chock/bin/gate.py` when it is
  missing, so a person's commit passes while a stop is in force in a repository with no policy.
- **A `CHOCK_ALLOW` override names its approver.** The override's log line carries `approver`, the git
  `user.email` of the person's shell, beside its `policy_id`. It stays in the local `0o600` log: `chock
  witness export` leaves it out, and Chock sends nothing.
- **`chock install --client gemini-cli` is retired: use `--client antigravity`.** Google replaced Gemini CLI
  with Antigravity CLI for unpaid and Google One users (2026-06-18), and Gemini CLI is not optimized for
  Gemini 4 Argon, so chock no longer builds a Gemini CLI extension. `--client gemini-cli`, or a selection
  naming it, exits 1 with one line pointing to `--client antigravity`; `chock plugin build --format gemini` is
  gone. `chock sync` still wires Gemini CLI's repo hooks (`.gemini/settings.json`) for paid users who run it.
- **Hardening: `chock review` defines checks from the base only.** With a base ref, the built-in checks and
  the checks the base's `.chock/config.yaml` declares are the whole registry. A check a pull request adds
  to its own config, or a built-in it redefines there, is neither run nor part of `command_set_hash`.
  A check a pull request both adds and requires is not required of that pull request: `chock review require`
  prints that it is required from the merge on. Without a base ref the working tree still defines.
- **`chock review emit|verify|require` print evidence-derived text inert** (attestation fields, producer id,
  failure strings), so contributor-written evidence cannot move the cursor or fake a verdict line in a terminal or CI log.
- **One shared runtime beside the per-agent entries.** `chock sync` writes `.chock/bin/_chock_runtime.py`, the
  stdlib-only guard logic every `.chock/bin/<agent>.py` loads from its own folder, and each entry shrinks to
  its vendor's adapter and dispatch. Plugin packages (`chock plugin build`, `chock install`) ship it beside
  their entry. The module is bytecode-cached, so the hook no longer recompiles about 3,400 lines on every
  call. An entry refuses every call, in its client's own grammar, when the shared runtime is missing,
  unreadable, fails to import or carries another version's digest; it never allows. Verdicts are unchanged.
- **Internal: the gate runner is a package, `chock.gate.runner`, no longer one 1,482-line file.**
  Ten modules (constants, context, actor, kinds, script, log, material, report, verdict, cli), each
  under 300 lines and with no import cycle. Every public name, and the private helpers chock's own
  code reads, is re-exported, so `from chock.gate.runner import ...` keeps working (the other private
  helpers and stdlib imports now live only in their module); `python -m chock.gate.runner` still runs
  the command line. The vendored `.chock/bin/gate.py` stays
  one stdlib-only file: `chock.gate.assemble` builds it from a prelude and the modules' numbered
  fragments, refuses to build if a declared module or fragment is missing, and its output is
  byte-identical to the old `runner.py`. No change to what any gate decides.
- The vendored runtime renders byte-identically on every supported Python. Five f-strings whose replacement fields held
  quoted strings were printed with different quotes by `ast.unparse` on Python 3.12.3 than on 3.12.13, so `chock sync`
  on one patch level failed `sync --check` on another. They are rewritten, so the next `chock sync` rewrites `.chock/bin`
  once.
- **The workflow `chock sync --ci` installs refuses a pull request that weakens the policy set.** A
  new step runs `chock check --only baseline --base "origin/$BASE_REF"` on `pull_request`, before the
  compiled gates, with the base branch passed through `env:` (never `${{ }}` in shell text) and read
  from the checkout's full history (`fetch-depth: 0`); a base that does not resolve fails the step.
  chock's own CI already ran it; adopters now get it on their next `chock sync --ci`. A
  `pull_request` run uses the pull request's own copy of the workflow, so a pull request that also
  deletes the step is not caught by it; nothing yet checks the installed workflow against the template.
- **The write-path door of a shell guard or an event script is declared and validated (DET-6).**
  `hook.script` runs only from the git hook, so it keeps its `commit`/`push`/`commit-msg` events;
  the Edit/Write door is a `hook.gate` with `tool_use` in `on` -- `kind: script` for logic, or a
  path gate (`content_regex`, `forbidden_path_regex`, `content_pattern: '(?!)'`) as
  protect-agent-config ships. New `manifest_write_path` errors: a `hook.script` event outside the
  git events (the message names both gate forms), a `'(?!)'` gate with no path (it can never
  refuse), and a guard's path gate without `tool_use`. The validator no longer crashes with a
  `KeyError` on `hook.script.on: [tool_use]`. Schema descriptions and `spec/script-backed-gates.md`
  state the pairing.
- **The per-session tool-call log redacts what it stores:** a command's first line and a path pass through the same
  scan-secrets redaction as the decision log, and URL userinfo inside a command is removed. `.chock/state` is created
  owner-only (the log files already were). Changes the vendored runtime: a person runs `chock sync` to render it.
- **`chock status` prints the policy table inert:** ids, states and coverage cells read from the repo can no longer
  move the cursor, recolour or fake a row on a terminal.
- **Command output no longer crashes on a character the stream cannot encode.** `chock check` on a
  Windows runner (stdout cp1252) raised `UnicodeEncodeError` on U+FFFD while printing eval results. The
  stdout wrapper now retries with `backslashreplace` in the stream's encoding; text the encoding can
  represent prints unchanged.
- **`chock stop --everywhere`: one stop for every agent on the machine.** It writes
  `~/.chock/stops/_everywhere.json`, and while it exists every Chock hook refuses every tool call, in every
  repository and session: the sync hooks, every plugin's `--stop-check`, the MCP gateway, and an agent's commit
  or push at the git hooks. An unreadable, corrupt or non-regular file refuses too. `chock resume --everywhere`
  is person-only (no agent shell, a TTY, the typed word `everywhere`) and lifts no per-repository stop.
  `chock status` and `chock doctor` show it; inside a repository both commands log with `"everywhere": true`.
- **A fresh clone arms itself again, from what is committed: `chock sync --committed`.** Since `chock sync` became
  person-only, the SessionStart hook could not arm a clone from inside an agent's session. `--committed` takes only
  `--repo`, runs under an agent marker, and refuses (the same person-only message, naming the file) when
  `.chock/config.yaml`, `chock.lock` or anything under `.agents/policies` differs from HEAD or HEAD cannot be read;
  otherwise it is the normal recompile. Every other `sync` form stays person-only. The SessionStart arm calls it;
  the AGENTS.md pointer block, README and docs now say a person runs `chock sync` to change what is enforced.
- **`chock sync` wires Factory Droid, goose, OpenHands and Mistral Vibe.** The agent list comes from
  agentseam's adapter registry: every adapter is a valid `supported_agents` name (`factory-droid`, `goose`,
  `openhands`, `mistral-vibe`, `cline`), and every one whose hook config sits in the repository as JSON or TOML
  gets its hook entries and a `.chock/bin/<agent>.py` runtime. Vibe's rules go in one owned block in
  `.vibe/hooks.toml`; goose's go in `.agents/plugins/chock/hooks/hooks.json`. Each answers in its own
  grammar; none can prompt, so an ask is a refusal there and `CHOCK_CAN_ASK` is 0. Cline (one executable per
  event) and Junie and Kimi Code (home-directory config) are selectable but not yet wired.
- **Sync prints each wired agent's pre-tool row from agentseam's tier table**, with its basis and date, and
  says "Untested" for an agent chock has no live witness of.
- **agentseam is pinned to main commit bebbfa6** as a direct reference until its next release.
- **Hardening: `chock sync` refuses an agent config that is a symlink.** Writing hooks into
  `.claude/settings.json` and the other merged vendor configs now goes through the same no-follow writer as
  the MCP registration: a link at the file or any directory above it stops the sync, and nothing is written.
  The merged config file is now written with owner-only permissions.
- **Canonical tagline: "A kill switch for your coding agent's wrong moves."** It replaces the old
  "guardrails" / "governance-as-code" lines in the README (tagline, hero alt, and the sub-line "Chock kills
  that action, nothing else: no suggestions, no rewrites."), `llms.txt`, the PyPI summary
  (`[project].description`), the CITATION.cff abstract, the chock and org social banners, and the generated
  marketplace description. The Devin marketplace description reads "A best-effort kill switch for your
  Devin agent's wrong moves."
- **Tagline: "Blocks your coding agent's wrong moves before they land."** It replaces "A kill switch for
  your coding agent's wrong moves.", since Chock blocks one action and never stops the agent. Changed in the
  README (tagline, hero alt; the sub-line now reads "Chock blocks that action"), `llms.txt`, the PyPI
  summary, the CITATION.cff abstract, the chock and org social banners, and the generated marketplace
  description. The Devin marketplace description reads "Blocks your Devin agent's wrong moves before they
  merge."
- **Devin marketplace description now reads "Blocks your Devin agent's wrong moves before they land."**
  Devin has hooks, so its description takes the standard tagline form in place of "before they merge."
- **A deleted guardrails toggle file no longer refuses a turn end (Codex witness, 2026-10-07).** An absent
  `.chock/guardrails.json` means every member is on, so deleting it only tightens. The turn-end check now
  passes it and drops the stale record; `chock bundle status` still reports it. Deleting the repository file
  still refuses when the user file that then governs switches a member off or has no record. A file changed,
  created with no record, unreadable or a link still refuses.
- **The turn-end checks judge every workspace root.** A Stop that names several `workspace_roots` (Cursor)
  checks the payload's `cwd` and every root inside a repository, one per repository, and reports each
  root's findings under its own name. They checked only the first root.
- **`chock status --verify-log` prints every log-derived value inert** (break fields, chain start, folder labels, the
  confirmed label), and `--head` accepts `<seq>:<sha256>@<log>` to confirm a kept head only in the log it came from.
  The printed head now carries its log and says a head needs keeping outside anything the log's writer can write.
- **Policy labels, install warnings and witness notes now use short plain sentences (VOICE-3a).** The grade text
  that `chock install` prints and the catalog's registry reads no longer chains clauses with semicolons, and no
  longer says "judged" or "fails open". A gate that runs only at turn end now reads "blocks at turn end only. It
  does not check a file write when it happens". Devin's label and the labels of clients graded from agentseam's
  tier table say "a hook error lets the action through" where they said "fails open" or "fail mode open". No
  label claims more than before, and every caveat is kept. Code that matches the old wording, such as the
  catalog's `tools/label_honesty.py`, needs the new text.
- **`chock validate` no longer warns on the `my-` prefix `chock new` adds.** INT-3 (verb-first
  ids) took `my` as the first word of every policy scaffolded outside a catalog, so
  `my-block-marker` warned "does not start with a verb". It now reads the word after the
  prefix: `my-block-marker` passes, `my-tf-destroy` still warns.
- **`chock witness export` re-keys every record's `target` fingerprint** with a random key made for that export and
  discarded, so equal targets still match inside the file but a guessed path or command cannot be confirmed offline.
- **Hardening: repo YAML cannot hang or crash the guidance server or `chock check`.** Only string entries
  of `policies.disabled` are read (an alias-built nested value is no longer stringified), and
  the guidance config's nesting limit is measured on parser events, so compact block nesting is refused
  like bracket and indent nesting.

## 0.15.2 — Script hashes skip Python bytecode

- **Script hashes skip Python bytecode.** A `.py` guard that imports a sibling package makes
  Python write `__pycache__` into `implementations/` the first time it runs. The registry scan
  and the determinism check hashed those `.pyc` files, so `chock registry scan` drifted as soon
  as `chock check --only evals` had run a guard. Both now hash only shipped files, through one
  predicate. The shellcheck sweep also leaves `*.py` guards out: their sh trampoline header made
  discovery by shebang hand their Python bodies to shellcheck.

## 0.15.1 — Plugins ship their guard's shared packages

- **Plugins ship their guard's shared packages.** The Claude, Codex, Copilot, Cursor and Devin
  plugins copied only `implementations/<id>.py`, so a guard that imports a sibling package such
  as `chock_shellparse` crashed with `ModuleNotFoundError` and asked instead of denying. Each
  plugin now also carries every directory under `implementations/` that has an `__init__.py`
  (its `.py` files, recursively, no `__pycache__`) beside the guard.

## 0.15.0 — Script gates judge only the findings a change introduces

- **Script gates judge only the findings a change introduces.** A `kind: script` gate that prints
  `{"findings": [{"key", "path", "line", "message"}]}` on stdout is run again on the baseline text
  (`"baseline": true`; HEAD at commit and Stop, the range base at push and ci, the disk before the
  write at PreToolUse), and only findings whose key the baseline lacks count, including a
  violation created by deleting a line. No new findings allows; otherwise the change-run's exit
  code decides and the reason lists just the new findings. A script that prints no findings
  document behaves as before. The two runs share the 30s budget. The gate log records
  `new_findings` and `baseline_findings`. Agent-event HEAD reads now resolve from `repo_root`, so
  a root below the git top-level finds its baseline (and a `content_regex` waiver already in
  HEAD). Vendored runner resynced; run `chock sync`.

## 0.14.0 — Gates on any tool call that can ask or warn, agent commits detected, and guards that run on any command

- **Eval cases can expect `ask` and `warn`.** `execute.expect` is now `allow | block | ask | warn`.
  At the agent events (`tool_use`, `stop`) the gate runner's exit 3 replays as `ask` and 4 as `warn`
  (a Stop `ask` warns, as it does live); at `commit` and `push` an `ask` gate's refusal reads as
  `ask`, not `block`, and a `warn` gate as `warn`; a `pre-commit`, `pre-push` or `commit-msg`
  script's exit 3 is `ask` and 4 is `warn`. A gate's declared `action` still caps a script's
  verdict. An `expect: block` case whose gate asks or warns now fails, saying so. The runner gains
  `judge()` (exit code and verdict); `run()` and every exit code are unchanged. Vendored runner
  resynced; run `chock sync`.
- **A `tool_call` script asks and warns too.** Exit `3` asks the person and exit `4` warns, as at
  every other event, and the gate's declared `action` caps the verdict and any refusal: a warn
  gate never denies a tool call, an ask gate never denies outright.
- **A gate can warn or ask instead of blocking.** `hook.gate.action` was documented as
  `block | verify | warn`, the schema accepted only `block`, and the runner ignored it. It is now
  `block` (default), `ask` or `warn`, and `verify` (a value of `enforcement`) is refused. `warn`
  never blocks: at commit, push and ci the reason is printed (a `::warning::` annotation in CI) and
  the exit is 0; in the agent Claude Code gets it as PreToolUse `additionalContext` (no
  `permissionDecision`, so its permission prompt is untouched), other vendors get stderr and the gate
  log, and at Stop it is a message, never a block. `ask` asks the person in the agent
  (`permissionDecision: ask` where the vendor honours one, a deny elsewhere); at commit and push it
  refuses unless `CHOCK_ALLOW=<policy-id>[,...]` is set on that command and it is not an agent commit;
  in CI and at Stop it is a warning; the mcp-gateway blocks it. A `script` gate chooses its own
  verdict by exit code (0 allow, 1 block, 3 ask, 4 warn) under its declared action; an exit 1 with no
  words or a crash signature is undecided and takes the declared action. Script-backed hooks read
  exit 3 as ask and 4 as warn, through the runner, which a script-only policy now vendors. The gate
  log records `warn` and `ask`, and `chock status --only log` counts them. A policy whose only
  mechanism warns is no longer credited as enforcing. Vendored runtimes and runner resynced; run
  `chock sync`.
- **An agent's commit is detected without opt-in.** `CLAUDECODE=1`, a non-empty `AI_AGENT` (both set
  by Claude Code's Bash tool and witnessed reaching a git hook), or any variable named under
  `agent_commit_env:` in `.chock/config.yaml` now marks a commit as an agent's, as `CHOCK_AGENT_COMMIT`
  always did. `CHOCK_AGENT_COMMIT=0` wins over every marker, for a person's git in an agent's
  terminal. Codex, Cursor and Copilot markers stay unverified. A person whose shell exports
  `CLAUDECODE` or `AI_AGENT` now sees their own waivers ignored until they set `CHOCK_AGENT_COMMIT=0`.
  Eval cases are judged as a person's commit whoever runs them.
- **Installing hooks no longer erases a guard's coverage.** `chock install-hooks` auto-compiled
  any hook policy without git-hook output, but a guard-only or `tool_use`-only policy has none by
  design, so the recompile rewrote its coverage as a git-hook-only view and every agent read
  `none`. A policy with any compiled surface is now left alone; a true drop-in still compiles.
- **A hook can carry both a `gate` and a `script`.** `hook` was exactly one of the two, so a
  policy with a pre-commit script could not also gate the write path. The schema now takes at
  least one; the git-hook emitter compiles both (the script's event shims plus the gate's
  `gate.json` and shims), the tool_use surfaces compile the gate, and coverage is credited per
  surface as before. DET-5 still pins `hook.script.on` to the scripts on disk. A gate and a script
  may not both run at the same git event (`manifest_script_events`): they would share one shim.
- **`test_integrity` honours its waiver at agent events the way `content_regex` does.** At
  `tool_use` and an agent's commit the `allowlist_pragma` was ignored outright; now a waiver counts
  only when that line is already in HEAD, and a waiver the agent adds still does not.
- **The eval runner resolves the command guard by name and replays more than commit and push.**
  The guard is `implementations/<id>.sh|.py` (else the legacy map), so helper modules and gate
  scripts are never taken for it, and a `.py` guard runs under Python. An `execute` case may set
  `event: tool_use` (`pre-tool-use`) or `stop` with `writes` (and `head_files`, `added`), replayed
  through the real gate runner at that event. It may also set `event: pre-commit`, `pre-push` or
  `commit-msg` to run the policy's event script in a staged throwaway repo (`files`, `message`,
  `stdin`); exit 0 allows, a refusal blocks, a crash is an error. These cases count as executable,
  not tier 3. Vendored runner resynced.
- **A gate can judge any tool call by its name.** `"on": [tool_call]` with `params.tools` (globs such
  as `mcp__Firecrawl__*`, `WebFetch`, `mcp__*`) runs a `content_regex` (over the JSON-serialised tool
  input) or `script` gate at PreToolUse; a script gets `{"event": "tool_call", "repo_root", "tool",
  "input", "session"}` and answers by exit code, allow or block. It is emitted for Claude Code, Codex
  CLI, Cursor, Gemini CLI and Copilot, the vendors whose vendor facts record a tool vocabulary;
  Antigravity, Devin, Grok, Tabnine and Windsurf get no entry and coverage credits them nothing for it.
  Run `chock sync` to pick it up; vendored runtimes resynced.
- **A gate can guard writes outside the repository.** A gate declaring `outside_repo: [<glob>]`
  (absolute, or starting with `~`, expanded per machine; Windows paths compare the Windows way)
  receives writes to matching absolute paths, e.g. `~/.claude/memory/*`; every other outside write is
  still ignored. Judged at PreToolUse only: Stop reads the worktree through git and cannot see them.
- **Script gates can ask what happened earlier in the session.** Hooks for a `tool_call` script gate
  append a record per tool call (tool, a path, command first line or URL without query, outcome) to
  `.chock/state/<session_id>.jsonl`, last 500 kept, files older than 7 days pruned, never file
  contents or environment values. Scripts receive `"session": {"id", "log_path", "tool_use_id"}` and can
  import the vendored stdlib helper `chock_session.py`. `chock sync` adds `.chock/state/` to
  `.gitignore`. Nothing leaves the machine; the format is in `spec/session-log.md`.

- **In-agent gates judge what changed, and honour committed waivers.** At `tool_use` (PreToolUse
  and Stop) a waiver already in HEAD is now honoured, so a line a human waived and committed no
  longer blocks the agent forever; a waiver the edit or turn adds is still ignored. At Stop the
  added lines are the diff of the file on disk against HEAD (a new file is all added), and a
  whole-file Write is diffed against the current disk file, so an old violation in a touched
  file no longer blocks every turn end. The baseline is the disk at PreToolUse and HEAD at Stop.
  `dependency_allowlist` and `test_integrity` now run at `tool_use` too, so a policy declaring
  `"on": [commit, tool_use]` for them gets in-agent gates. Commit, push and ci are unchanged.
  Vendored runner resynced.
- **A policy can carry a shell guard and a content gate together.** A policy with an
  `implementations/<id>.sh|.py` guard and a `hook.gate` whose `"on"` includes `tool_use` used to get
  only the guard at the write path; the gate was dropped. Both now compile, on the pre-tool-use
  surface for claude_code, cursor, codex and the other vendors with a recorded write vocabulary,
  and in the Copilot hooks file, each in its own fragment so neither overwrites the other. A policy
  reads as installed for an agent only when every compiled entry is present, so a missing gate entry
  no longer earns the credit the guard's entry alone used to. Run `chock sync` to pick it up.
- **A `rule` can carry a `hook.gate`.** The gate is the same control on a second surface, as
  `hook.script` already was: the rule text stays the ambient line and the INDEX entry, and the gate
  compiles to the git-hook, pre-tool-use, stop and ci surfaces as an `artifact: hook` gate does.
  A rule with a payload other than `rule` and one hook is still a `manifest_payload` error.
- **Script-backed hooks can run at `commit-msg`.** `hook.script.on` accepts `commit-msg`, backed by
  `implementations/<id>-commit-msg.{sh,py}`. `chock sync` installs a `commit-msg` dispatcher beside
  `pre-commit` and `pre-push`; git's message-file path arrives as `argv[1]` and the exit code is the
  verdict. `chock check` pins the declaration to the script both ways (DET-5), and the eval runner
  does not treat the script as a command guard.
- **A command guard now runs even when the command will not parse, and a crash is no longer read as a block.**
  A trailing backslash, an unbalanced quote or PowerShell quoting (`Remove-Item -Recurse C:\`) made
  `shlex.split` raise, which asked the user for every guard and never let a guard's raw-string branch
  run. The guard now always runs: argv is a whitespace split when `shlex` fails (`CHOCK_ARGV_FALLBACK=1`
  says so; the POSIX split is unchanged when it succeeds) and `CHOCK_RAW_COMMAND` is the exact command.
  Guards also get `CHOCK_TOOL` (`bash`, `powershell`, `shell` or `unknown`) from the hook payload's tool
  name. An exit 1 is a block only when the guard printed a reason: exit 1 with empty output, a Python
  traceback or a shell syntax error is a crash and asks, like any other non-zero exit. Guards that print
  a reason and `exit 1` still block. Vendored runtimes resynced; the contract is in
  `spec/script-backed-gates.md`.
- **`--no-registry-check` also skips script integrity.** DET-2 compares a policy's script hashes
  with the registry, so it is a registry check, but it ran even when the caller asked for none.
  That was already true of hook artifacts; since a rule's hook is now hashed too, a catalog
  validating its own source policies (which have no registry entry) was refused. The default
  still runs DET-2.

## 0.13.0 — Copilot gates the content an agent writes, and a policy reaches every clone

- **An agent's commit cannot waive its own refusal.** A `// chock: allow <rule>` waiver is a
  reviewer's decision, but at commit the gate honoured every waiver in the staged text, so an
  agent that ran `git commit` itself could add the waiver after a refusal and pass (seen with
  Copilot in VS Code). With `CHOCK_AGENT_COMMIT` set in the committing shell, the pre-commit gate
  now judges the commit at the event `agent-commit`, outside the waivable events: a waiver the
  commit adds is ignored, one already in HEAD still counts, and the refusal says so. Script
  gates receive `agent-commit` as `event`. Human commits are unchanged. No vendor environment
  variable is detected automatically, as none is verified to reach a git hook. Push and CI are
  unchanged. Vendored runner resynced.
- **A policy's `build/` folder now reaches every clone.** Policies install under
  `.agents/policies/`, and a policy can ship a Python package with a `build/` sub-package (the
  java-security policy does). Java and Gradle repos, and many global gitignores, ignore `build/`,
  so that folder was never committed and a fresh clone, CI checkout or Codex worktree crashed the
  gate with `ImportError: cannot import name 'build'` -- after which the hook refused every edit.
  `chock init` and `chock sync` now append `!.agents/policies/` and `!.agents/policies/**` to
  `.gitignore`, the same way they already keep `.chock/bin/` tracked. `__pycache__/` and `*.pyc`
  under the policies stay ignored, and your own top-level `build/` stays ignored too. Run
  `chock sync` once and commit the missing folder.
- **Copilot and VS Code get in-editor enforcement for content gates.** A policy whose gate judges
  the files a write leaves behind (the catalog's `java-security`, `pin-github-actions`) used to
  read `enforced-at-commit` for `copilot` and `vscode`, because chock's own `.github/hooks/chock.json`
  only carried shell-command guards. It now also carries, per content gate, a `PreToolUse` entry over
  `Edit|Write` (the tool names seen live: `Edit {path, old_str, new_str}`, `Write {path, file_text}`)
  and a `Stop` entry that re-reads what the turn left on disk, both in the same entry shape as the
  guard entries (`bash`, `command`, `powershell`, `windows`, `timeout`, `timeoutSec`) and both running
  the vendored `vscode_copilot` runtime in `--gate` mode. `chock sync` reports the grade the matrix earns
  once they are installed, and `enforced-at-commit` until then. `Stop` is registered alone: Copilot fires
  `agentStop` beside it, and registering both would run the gate twice.
- **The Copilot runtime answers in the top-level dialect it was seen honouring.** A `PreToolUse` deny
  now carries top-level `permissionDecision`/`permissionDecisionReason` (a top-level deny stopped an
  `Edit` in VS Code agent mode, 2026-09-28) beside agentseam's nested `hookSpecificOutput`, and a `Stop` block carries
  top-level `decision`/`reason` beside its nested one. Which of the two Stop forms Copilot reads is not
  yet isolated, so both are written; no other vendor's answer changes.
- **agentseam 0.3.5.** Its Copilot adapter reads a `Write` call's `file_text` as the file's
  content, parses the camelCase `agentStop` payload as a turn end rather than a tool call, and
  writes `bash` and `powershell` keys in the hook entries it generates. Vendored runtimes and
  their goldens are re-rendered; the next `chock sync` rewrites `.chock/bin`.

## 0.12.1 — Plugin hooks that start on Windows

- **A plugin's hook starts on Windows.** Every plugin package (claude, cursor, codex, copilot,
  devin) ran its runtime with a bare `python3`, which on Windows is often missing or the Store
  stub that exits 9009; the hook failed to start and Claude Code let the command run. Each
  package now ships `scripts/launch.sh` beside its runtime, and its hook runs it through git's
  own sh (`git -c "alias.chock-sh=!sh" chock-sh "<plugin root>/scripts/launch.sh" ...`), under
  bash, PowerShell or cmd.exe alike. The launcher starts the first of `python3`, `python` and
  `py` that actually runs Python 3.11+, or refuses with exit 2. The plugin descriptions now say
  it needs git and a Python 3.11+, not python3.

## 0.12.0 — Hooks that run on every machine and refuse when they cannot judge

- **Agent hooks run on every machine, not just the one that last ran `chock sync`.** Hook
  commands in committed agent configs named that machine's absolute Python (even a deleted
  temporary one), so on any other clone every hook failed to start -- and Claude Code and Codex
  treat that as non-blocking, so the gate silently did nothing. Every in-agent entry is now
  `git -c "alias.chock-hook=!sh .chock/bin/launch.sh" chock-hook .chock/bin/<agent>.py ...`,
  read identically by bash, PowerShell and cmd.exe; git runs it from the repository root, so a
  session started in a subdirectory is guarded too. The committed `.chock/bin/launch.sh` runs
  `git config chock.python` (written to the clone's local config by `chock sync`) or the first
  `python3`/`python`/`py` that actually runs Python 3.11+ (the recorded one is probed too: a venv
  whose base Python is gone still exists), and with none refuses (exit 2) with a fix-it message.
  With no launcher at git's top level (a nested repository, an unsynced clone) the command
  refuses the same way; bash-as-`sh` used to exit 127 there, which agents let through. Sync
  records its interpreter only when `--repo` is a repository's top level. Cursor's shell and pre-tool entries now set `failClosed`. Re-running
  `chock sync` elsewhere is a zero diff; entries in the old form are replaced at the next sync.
  `chock check` reports a missing or git-ignored launcher as a dangling hook target.

- **agentseam 0.3.4.** Claude Code's shell guards also match its `PowerShell` tool (Windows' default
  shell tool, where `Bash`-only guards never fired); Codex gets a pre-write gate on `apply_patch`;
  a policy handler's stray stdout can no longer turn a deny into an allow; Copilot CLI's camelCase
  payloads are read. A chock helper no longer shadows agentseam's Copilot input reader inside the
  single-file runtime (which made every Copilot guard allow), and a test now fails on any such clash.
  Copilot's PowerShell entries keep the hook's exit code, and refuse (exit 2) when no command ran at
  all: a bare `exit $LASTEXITCODE` exits 0 then, which is an allow.
- **A gate judges an absolute path as the repository file it names.** Claude Code and Cursor send
  `file_path` absolute; scoped gates matched repo-relative globs against it, so `pin-github-actions`
  allowed `actions/checkout@v4` written by the agent. Paths are made repo-relative first (drive
  letters, backslashes and case folded on Windows; a path outside the repo stays out of scope). A
  write through a symlinked folder is judged under its target's path as well as the one named.
- **A guard that cannot run asks instead of allowing.** No usable bash, or a command `shlex` cannot
  parse (`rm -rf / #'`), used to allow. Both now ask, naming what to install. Bash is found from
  `git` (Git for Windows' `bin\bash.exe` first, never System32's WSL launcher or a WindowsApps
  stub), found once per process, and runs with Git's `usr\bin` on PATH.
- **A hook naming a missing gate or guard refuses** and says to run `chock sync --repo .`, instead of
  allowing silently. A re-entered Stop is still let through so a refusal cannot trap the turn.
- **A gate never judges its own policy's files or the generated tree.** java-security refused the
  commit that adopted it (its own eval suite and setup page) and blocked every Stop until then. Each
  gate now skips `.agents/policies/<its id>/` and `.chock/compiled/<its id>/`, and nothing else: a file
  planted anywhere else under `.chock/` is judged like any other.
- **Git output is decoded as UTF-8 on every console**, so the Stop gate no longer skips non-ASCII
  paths on Windows, and a match printed to a cp1252 console no longer crashes the gate.
- **The PowerShell pre-commit probe no longer blocks the commit** when a candidate interpreter is
  missing or is the Store stub (PowerShell 5.1 made that a terminating error).
- **Sync fails when an agent's hooks could not be wired**, after wiring the rest, naming each agent
  and why. It used to print one warning and exit 0 with that agent ungated.
- **Sync says when an agent needs you to trust its hooks.** Codex (and grok) skip an untrusted
  project hook without a word; sync now prints an ACTION NEEDED line with the agent's own steps.
- **gemini_cli gets the write gate it was compiled.** Its fragment was never merged into
  `.gemini/settings.json`; only the turn-end check caught a bad `write_file` or `replace`.
- **Runtime bundling tolerates a reordered agentseam import block.** An exact-block anchor stopped
  matching agentseam 0.3.4's hoisted imports, and every runtime failed to render.
- **`chock check` is about 2.5x faster**: each YAML text is parsed once with the C loader, each bundled
  module is split once, and bash is probed once per process.
- **INDEX.md says where a gate runs.** The generated index headed its gates "enforced
  automatically at commit/push", so an agent reading it could expect nothing until a commit --
  while a gate compiled for tool use refuses the write in the turn. The heading now says gates
  run at commit/push and in the agent where noted, and each gate declared `on: tool_use` ends
  with "Also checked in the agent: before a write, or at the end of the turn, depending on the
  agent." Adopters pick it up on their next `chock sync`.

## 0.11.4 — An edit is judged as the file it would leave, and bytecode no longer fails a pack

- **An edit is judged before it lands, not only at the turn's end.** Claude Code changes an
  existing file with `Edit` or `MultiEdit`, whose payload carries only the text replaced and the
  text put in. The write gate judged that fragment alone, with no imports, class or neighbours
  around it, so a policy that reads whole files -- java-security's SQL rule, for one -- found
  nothing, and the edit went through; only the Stop hook refused it afterwards. The first real
  Claude Code run of the java-security agent kit showed exactly that: an edit adding
  `"... WHERE customer = '" + customer + "'"` was allowed at PreToolUse and refused at Stop.
  An edit is now judged as the file it would leave -- the file on disk with the call's
  replacements applied, in order, honouring `replace_all`, across CRLF files -- for Claude Code,
  and for the `oldString`/`newString` and `old_str`/`new_str` spellings other clients use. A
  kind that reads added lines still judges only the text the edit introduces, so a line already
  in the repository does not count as added. When the file cannot be rebuilt (the text to
  replace is not there, so the call itself will fail) the fragment is judged as before.
- **The write gate can read a Codex `apply_patch`.** Codex CLI writes with one tool whose only
  argument is the patch text, so the gate had no path and no content to judge. Each file the
  patch adds or updates is now rebuilt from disk, per Codex's documented patch format, and judged
  whole; `added_lines` sees only the lines it adds. Codex's hooks are not yet wired to call the
  gate before a write -- only at the turn's end -- so this is the runtime half of that.
- **Bytecode no longer makes an untouched pack fail `chock check`.** A script gate runs its
  implementation out of the pack directory, so the first gate run writes `__pycache__/` there --
  per interpreter version, and more of it as more rules are imported. The lockfile's pack hash
  counted those files, so after an agent's tool calls had run the gate, `chock check --only
  verify` reported the pack as changed (`java-security: hash mismatch`) with nobody having
  edited it; the first Copilot run of the java-security agent kit on Windows hit exactly that.
  The pack hash now leaves `__pycache__/`, `.pyc` and `.pyo` out, as plugin packaging already
  did. A lockfile written while bytecode sat in a pack is reported once; `chock sync` rewrites it.

## 0.11.3 — A global `bin/` ignore no longer takes the gate out of a repository

- **A global `bin/` ignore no longer takes the gate out of an adopter's repository.** The `bin/`
  rule in the Visual Studio, .NET and Java gitignore templates, common in a developer's global
  excludes file, matched `.chock/bin/`: `git add -A` never tracked the runtime every agent hook
  runs, and a clone, a CI checkout or a `git clean -x` left `.claude/settings.json`,
  `.cursor/hooks.json`, `.codex/hooks.json` and `.devin/hooks.json` naming a file that was not
  there. Claude Code reported `SessionStart:startup hook error ... can't open file
  '.chock/bin/claude_code.py'`, and no gate judged anything from then on: a hook whose script
  cannot start refuses every call with an unrelated error on a client that reads its exit code 2
  as a block, and lets every call through on one that treats a failed hook as non-blocking.
  `chock init` and `chock sync` now add `!.chock/bin/` and `!.chock/compiled/` (and `/**` under
  each) to the repository's .gitignore, which outranks a global excludes file.
  Existing adopters get the rules at their next `chock sync`; commit them with the files.
- **`chock check` names a hook target git would not keep.** The dangling-hook check caught only a
  runtime that was missing here. It now reports a runtime that git ignores, naming the rule and
  where it lives, and covers the compiled gate a hook hands the runtime as well as the runtime
  itself.

## 0.11.2 — The plugins page states each client's own crash answer

- **The plugins page states each client's own answer to a crashed guard.** Every tree's
  `PLUGINS.md` said a crashed guard "asks -- on Codex CLI, denies", naming Codex on the Cursor,
  Copilot and Devin pages alike. The sentence is now taken from the tested `honours_ask` claim for
  the tree's client: an ask where the client prompts (Claude Code, Cursor, VS Code Copilot), a
  refusal where it cannot (Codex CLI, Devin), and an untested ask where chock holds no tested claim.

## 0.11.1 — The plugins page tells a gate from a guard

- **The generated plugins page tells a gate from a guard.** `chock marketplace build` wrote one
  fixed paragraph per tree describing every enforcing package as a `PreToolUse` guard script
  that denies a shell command. Since 0.11.0 a package can carry a policy's gate instead, which
  judges what a turn writes rather than what it runs, so the published `PLUGINS.md` in every
  distribution repo misdescribed five of its fourteen enforcing packages -- and named
  `PreToolUse` even in the Cursor tree, whose guards hook `beforeShellExecution`. The paragraph
  is now derived from the hooks each package publishes: a `--guard` command makes a guard
  package, a `--gate` command a gate package, and each kind is described with the events its
  own hooks file wires, in that client's spelling. Where a client records no write-tool
  vocabulary the page says the gate runs at the turn's end only and the write itself is not
  judged. The page renderer moves to its own module, `chock.plugin.catalog_page`.
- **Documentation matches the code again.** A full audit of `README.md` and `docs/` against
  the source: the coverage-grade vocabulary (eight levels, and no agent reaches `enforced`),
  the adapter files `chock init` actually writes, a schema-valid example manifest, and the
  surface, vendor and format counts. `chock plugin build`'s summary line for the Cursor format
  now names its `preToolUse` and `stop` gate events beside `beforeShellExecution`.

## 0.11.0 — A policy's gate rides in its plugin, and Cursor gates a write and reports at the turn's end

- **Cursor gates a write and reports at the turn's end.** agentseam 0.3.3 records what a live
  probe of Cursor 3.21.18 showed: the generic `preToolUse` event fires for `Write` with the
  file's path and full content and honours a deny, and `stop` honours a `followup_message`
  that sends the agent back into the turn (a silent stop ends it, so that surface fails open).
  `chock sync` now compiles a Cursor write fragment and a Cursor stop fragment for a policy
  whose gate declares `tool_use`, and merges both into `.cursor/hooks.json` beside the shell
  guard, under their own event keys; Cursor's row gains the `stop` column. A flat Cursor entry
  carries no matcher, so the runtime answers every tool under `preToolUse` and judges only a
  write it recognises. A stop that already re-entered once (`loop_count`, Cursor's spelling of
  Claude Code's `stop_hook_active`) is not judged again. Pin: `agentseam==0.3.3`.
- **A policy's gate rides in its plugin, in every hook-carrying format.** A plugin installs at
  the agent, not in a repository, so it carried a command guard or nothing: a gate lived only
  where `chock sync` compiled it. `chock plugin build` now packages a policy whose gate declares
  `tool_use` -- the compiled `scripts/gate.json`, the runner beside it as `scripts/gate.py`,
  and for `kind: script` the policy's whole `implementations/` under `scripts/`, so a program
  that imports from beside itself still does -- wired to every surface agentseam records for
  the vendor and no other: Claude Code's package gates the recorded write tools at `PreToolUse`
  and the turn's end at `Stop`; Codex, Devin and Copilot record no write-tool vocabulary but
  block at the turn's end, so their packages carry the gate at `Stop` alone and say that the
  write itself is not judged; Cursor records `Write` at its generic `preToolUse` and a turn-end
  hook that hands a refusal back as a follow-up message, so its package gates the write and
  reports at `stop`, in Cursor's own flat entry shape. Each package states its posture (what is
  judged and when, refuses when it cannot decide, needs python3, the vendor's own caveat) and
  the skill claims its hooks. The bundled runtime looks for the runner beside the gate before
  the repository layout, and takes the repository from the event's working directory when the
  gate is packaged; a packaged script gate says `script_base: gate`, which the runner reads as
  "beside me" instead of "under the repository root". Runtime goldens regenerate (an emitter
  change, so a minor release).
- **A policy's own skill files.** A policy may carry a `skill/` folder: `skill/body.md` is
  appended to its rendered `SKILL.md` after the constraint block, and every other file there
  rides in the skill's directory in the Agent Plugins package and every store package -- a
  guided setup page beside the skill that opens it. `--check` sees a changed or removed file;
  every store now owns `skills/`, so a rebuild removes what the policy stopped shipping.

## 0.10.0 — A script gate's evals replay, and its ambient line names the script by file

- **A script gate's evals replay.** `chock check --only evals` runs a staged-files case against
  the compiled gate in a throwaway repository that holds only the case's own files -- whole
  for a declarative gate, whose JSON is the entire check, and empty-handed for a `kind: script`
  gate, whose program lives under the policy's `implementations/` and is resolved from the
  repository root. Every such case observed "not installed" and refused, so a suite could only
  pass by expecting `block`. The runner now copies the policy's `implementations/` to where the
  compiled gate names the script, as `chock sync` would have, before running the case.
- **A script gate's ambient line names the script, not its address.** The `on(...)` line an
  agent reads rendered the compiled `script` param, which is the file's path from the repository
  root and so differs between a catalog tree (`base/<id>/...`) and an adopter
  (`.agents/policies/<id>/...`). The packaged `SKILL.md` carries that line, so `chock plugin build
  --check` could not be clean in both places at once. The bare file name is rendered now, which is
  what the manifest declares; the `stability-script` golden moves with it (an emitter change, so
  this is a minor release under the stability rule).

## 0.9.3 — A `kind: script` gate that runs a policy's own program, and a native Devin plugin format and marketplace tree on agentseam 0.3.2

- **`kind: script` gate**: a `hook.gate` whose check is the policy's own program, for a check no
  declarative kind can hold -- a parser, a flow model over a method body, a rule table larger
  than `params`. The runner hands the script the same material every declarative kind reads
  (`{"event", "repo_root", "writes"}` on stdin: the staged blobs at commit and push, the write
  itself at tool use and at the turn's end) and carries back its exit code -- `0` allows, `1`
  refuses in the script's own words. A missing script, a crash or a timeout refuses in the
  runner's words, never allows. It is a write-path kind, so the existing emitters wire it to the
  write fragment and to `stop` unchanged: a script-backed policy now reaches every vendor a
  `content_regex` gate does. Until now a script could only be a shell guard (`--guard`,
  argv-shaped, never shown the file being written) or a git-event script (commit and push only);
  the gap a script-backed gate left was named in the catalog's own a11y changelog. `chock check`
  refuses a script name that is not a bare `.py` file name, and one the policy does not ship.
- **`devin` plugin format**: `chock plugin build --format devin` packages a policy as a native
  Devin plugin (`.devin-plugin/plugin.json` + `skills/<id>/SKILL.md` + a root-level `hooks.json`,
  not the nested `hooks/hooks.json` every other format uses). Same guard, same adapter,
  byte-identical to every other format -- only the envelope differs, and the hook command reaches
  its own bundled copies via a shell expansion of `$DEVIN_PLUGIN_ROOT`, the environment variable
  the vendor documents hook commands receive (agentseam records no `${...}` plugin-root token for
  Devin, unlike Codex or Cursor -- that expansion is chock's own inference, not a vendor-recorded
  token). Unlike every other hook format, the package claims no enforcement tier: the vendor's own
  docs call plugin hooks "currently best effort and fail open ... so don't rely on them for
  crucial guardrails yet," for local Devin sessions (the CLI and Devin Desktop) only, and the
  posture text says so instead of claiming a block.
- **`chock marketplace build --tree devin`**: Devin has no marketplace index file -- `devin
  plugins install` instead reads a repo's root `.devin-plugin/plugin.json` as a meta-plugin whose
  `optionalPlugins` point `git-subdir` entries at each built plugin, so `--tree devin` writes that
  root manifest in place of an index (a new `--url` is required; chock never reads `git remote`
  for it). `chock-market.lock` and `PLUGINS.md` cover the devin tree the same way they cover every
  other tree.
- **Pinned `agentseam==0.3.2`**, which records Devin's native plugin layout; the vendored runtime
  goldens moved with it (version stamp only, no handler change).

## 0.9.2 — `sync` no longer leaves a vendor's hook config pointing at a runtime it just deleted

- **Fixed: narrowing `supported_agents` on 0.9.1 left dangling hook entries behind (#151).**
  0.9.1 wired in-agent hooks only for the vendors `supported_agents` names and pruned a
  vendored runtime once its vendor fell out of that list, but neither step touched the
  vendor's own hook config file, which 0.9.0 had written for every vendor chock knew. An
  adopter who synced on 0.9.0 and then narrowed `supported_agents` on 0.9.1 (chock-example,
  chock-mise) ended up with `.cursor/hooks.json`, `.codex/hooks.json`, `.windsurf/hooks.json`
  and four more config files still naming a `.chock/bin/<vendor>.py` that `sync` had just
  deleted -- a hook whose command failed on every tool call, in a client that reported no
  error, while both `chock sync --check` and `chock check` reported clean. `sync` now
  uninstalls chock's entries from every vendor it no longer wires before pruning that
  vendor's runtime, the same removal path the installers already take when a policy stops
  compiling (deleting a config file that held only chock's entries). A repo already broken
  by 0.9.1 -- whose runtime is already gone, and only the config entry says a vendor was
  ever wired -- self-heals on the next `sync` too, as this repo's own `.agents/hooks.json`
  did (dogfooding turned up a live instance of #151 here: `antigravity` left `supported_agents`
  under #150 and its runtime was pruned, but the stale entry was never removed until now).
- **`chock check` catches a dangling hook target.** A new repo check
  (`check_dangling_hook_targets()`) reads every hook config chock can write and reports an
  error on any chock-written entry naming a `.chock/bin/` path that does not exist, with
  `chock sync` as the fix -- the exact shape of drift #151 left silent.

## 0.9.1 — The suite passes on Windows, a policy-less repo keeps its runtime, a pull request may not weaken the policy set, and a pre-release review closes the boundary cases

- **Fixed: Windows.** The `v0.9.0` tag ran the full matrix and every Windows `validate` job
  failed at the test step, on fifteen tests, while Linux was green -- the release shipped on
  that evidence. Two were the engine's: the vendored runtime was written in text mode, so
  Windows got CRLF and `chock sync --check` reported every `.chock/bin/<vendor>.py` as
  differing (and `chock validate` failed on the same drift); the matrix skip note printed a
  Windows path. The rest were the tests': two searched JSON text for a backslash interpreter
  path, one stringified a `Path`, and two ran `bash`, which on a Windows runner resolves to
  System32's WSL launcher rather than Git Bash. `hooks/runtime_vendor.py` now writes LF on
  every platform (`tests/test_sessionstart_arm.py` pins it); `tests/conftest.py` locates Git
  Bash beside `git` on Windows.

- **`chock init` keeps the gate outcome log out of the adopter's commits.** Every git hook
  appends to `.chock/log/gate-events.jsonl`, and `init` never ignored it, so an adopter who
  ran `git add -A` after onboarding committed a per-machine log that then changed on every
  commit they made (chock-mise had 38 records committed). `init` now appends `.chock/log/` to
  `.gitignore` once, respecting any rule already there; `chock validate` warns when the log
  is tracked anyway and says how to untrack it (`check_gate_log_untracked()`).

- **Fixed: a repo with no policies lost the runtime its session-start hook runs.** `chock sync`
  installs the arm hook first, which vendors `.chock/bin/claude_code.py` and points
  `SessionStart` at it, then the pre-tool/stop installer for the same file found no fragments
  and unlinked the runtime -- leaving a fresh `chock init` (chock-quickstart) with a hook to
  nothing. The installer now keeps a runtime any entry under any event key still runs
  (`_runtime_referenced()` in `hooks/in_agent_merged.py`); the unlink stands when nothing
  references the file. Two tests in `tests/test_sessionstart_arm.py` pin both sides.

- **`chock check --only baseline --base <ref>`: a pull request may not weaken the policy set**
  (POL-4). `protect-agent-config` refuses the agent's *shell* edit of `.chock/config.yaml`,
  best-effort, and nothing refused the same edit committed through any other path -- a policy
  could be disabled in the PR that needed it gone. `validation/checks_baseline.py` reads the
  config at the base ref and at the head and errors on every policy the head disables,
  downgrades to advisory or narrows to fewer surfaces; a base with no config is every policy
  enabled; widening is never a finding. CI runs it against the pull request's base branch;
  bare `chock check` skips it with a note because it needs a ref. Modelled on
  chock-java-security's `check-baseline`.

- **`gateway/gates.py` and `gate/runner.py` are asked the same question.** #145 found the
  two `content_regex` evaluators disagreeing on the per-line waiver at tool-use, and nothing
  had put the same text to both. `tests/test_content_regex_evaluators_agree.py` runs one
  fixture through the gateway evaluator and through the runner at each agent event and
  asserts one verdict per case, waiver cases included.

- **chock dogfoods `pin-github-actions`.** Its workflows were SHA-pinned by discipline alone;
  the catalog's policy (0.0.3, with the `applies_to.paths` bound from chock-catalog#93) is
  now in `.agents/policies/`, compiled to the git hook, the write path and the turn-end
  backstop, and listed in `docs/baseline-policies.md` and `docs/agentic-risk-coverage.md`.
  The bound is what keeps it off `docs/installation.md` and `docs/reviewer-evidence.md`, which
  quote an unpinned `uses:` line on purpose.

- **`chock add` refuses what a catalog must not hand it.** `shutil.copytree` dereferenced
  symlinks, so a pack carrying `leak -> ~/.ssh/id_rsa` installed the adopter's private key as
  a regular file in their repo; a manifest whose `id` differed from its folder installed as
  two policies (the lock and compiled tree under one name, the config under the other);
  `--ref <sha>` failed (`git clone --branch` takes a branch or tag) and `--ref` with a local
  path was ignored; a path-like id was a traceback. `add` now refuses symlinks and foreign
  ids before hashing, fetches a commit id by name, honours `--ref` for a local checkout, and
  reports a bad id as an error (`scaffold/add.py`).

- **`chock check --only verify` attests every pack `sync` compiles.** An empty or missing
  `chock.lock` over installed packs verified clean -- nothing was compared -- and a pack nested
  under `.agents/policies/<group>/` was compiled but never locked, since `build_lock()` read one
  level and `discover_policy_dirs()` every level. Both are drift now (a nested pack records its
  `path`), and a lock that is not JSON is a named failure rather than a traceback (`lock.py`).

- **`chock review require` judges by the stricter of the base's policy and the head's.** It
  read `required_checks`, the check registry, `attestation_floor` and `unattestable_paths` from
  the pull request's own `.chock/config.yaml`, so the change being judged chose what it was
  judged on. The required set and unattestable paths are now the union of base and head, the
  floor the higher, and a check both define runs as the base defines it; a recorded failure is
  never merge-ready, required or not (`review/policy.py`, `docs/reviewer-evidence.md`).

- **The baseline check compares reach, not size.** `{git-hook, ci-gate} -> {git-hook,
  ambient-rule}` kept the surface count and lost a gate, and a strict-subset test passed it;
  a base ref that did not resolve read as "no config there", which is every policy enabled;
  a base config that was not YAML was a traceback. A head that lacks any base surface is a
  weakening; an unresolvable ref and unreadable YAML are errors (`checks_baseline.py`).

- **A config of the wrong shape neither crashes nor quietly widens.** `policies:` null,
  `disabled: scan-secrets` (iterated as letters), a null or string override and
  `surfaces: 5` each crashed the resolver or the baseline check; `validate` now names each
  (`policy_toggles`), the resolver treats a bare string as one id or surface, and POL-1 holds
  in `sync` too: a mandatory policy listed in `policies.disabled` is compiled in full.

- **`egress_allowlist` reads a URL the way a fetch library will.** `https:\\evil.io`,
  `https:/evil.io` and `https:///evil.io` yielded no host and passed; `example.com\@evil.io`
  is one host to a browser and another to curl; `evil.io%00.example.com` matched the
  allowlist's suffix. Backslashes and slash runs are normalised, a host outside the DNS and
  IP character set is refused as undecidable, and an international host is matched by its
  punycode name (`gateway/gates.py`).

- **A gate pattern that does not compile fails `validate`, not the first commit it guards.**
  `content_pattern: "("` passed schema validation and `sync`, then every commit died with a
  `re.error` traceback (`checks_gate_shape.py`).

- **`sync` wires in-agent hooks for `supported_agents` only.** `chock init . --agents claude`
  followed by `sync` wrote ten vendors' hook files (`.cursor/`, `.codex/`, `.windsurf/`,
  `.devin/`, ...) and vendored ten runtimes; the SessionStart arm hook was installed whether
  or not claude was named (`recompile.wired_vendors()`).

- **`agentseam` bumped to 0.3.1.** Its own `dispatch.handle()` now refuses a handler that
  raises in the vendor's dialect, instead of letting the exception escape; every vendored
  runtime's `main()` gains the matching `_decide()`/`_report()` wrapping, so a policy handler
  that raises is answered with a deny instead of an unhandled traceback. `dispatch.py.tmpl`'s
  own try/except in `gate/runtime_bundle.py` already refused on failure from the outside and
  is now redundant with agentseam's inner one for the vendored runtimes this repo emits; it
  stays for this release as defense in depth rather than being pulled the same cycle as the
  bump. 0.3.1 also writes `dump()` output as LF on every platform, which chock's own code
  paths never call. Every adopter's next `chock sync` rewrites `.chock/bin/*.py`.

## 0.9.0 — In-session enforcement for content policies: the write path, the `stop` backstop, and the waiver that could not be self-served

- **The vendored runtime refuses when it cannot decide.** `handle()` in every
  `.chock/bin/<agent>.py` now wraps the judge: an exception escaping it used to exit the hook
  with a traceback, which every client reads as a non-blocking error -- fail-open, with the
  reason on a stderr nobody watches. It now returns a deny that carries the exception's type
  and message, the same rule chock-java-security's four doors adopted. Runtime goldens
  regenerated; the diff is the wrap and nothing else. `tests/test_runtime_fail_closed.py`
  raises inside the rendered bundle and asserts the deny.

- **The composite action installs the release it ships with.** `action.yml` defaulted
  `version` to `0.1.0`, so `uses: open-coder-ai/chock@vX` with no `version:` installed a
  release eight versions old. The default now tracks `pyproject.toml`, as does the
  `docs/installation.md` example, and `tests/test_release_surfaces.py` fails the build when
  either drifts from the version being released.

- **The line waiver is honoured only where a human staged the text** (#145).
  `scan-secrets`' published message says the per-line pragma is *not* honoured at tool-use,
  where the scanned text is a live tool argument an appended token could neutralise. The
  mcp-gateway evaluator agreed and never read `allowlist_pragma`; `gate/runner.py`'s
  `_kind_content_regex` did not agree and honoured it at every event. Harmless while
  `tool_use` emitted nothing; the moment the write path and `stop` routed through the runner,
  an agent refused at the write path could append the pragma to the line it was refused on and
  pass. `WAIVABLE_EVENTS = {commit, push, ci}` now names the events where a human staged the
  text and the pragma is read nowhere else -- an allowlist, so a new event defaults to
  unwaivable. The blob-level waiver for a forbidden path follows the same rule. The test that
  pinned the wrong side is replaced by four that pin the right one; the same line is still
  waived at commit. Vendored runner resynced.

- **In-session enforcement for content policies: the write path, and a `stop` backstop
  behind it** (#144). `emit_pre_tool_use` looked for a bash guard script and returned `[]`
  for everything else, so a policy declaring `on: [commit, tool_use]` got the commit half and
  nothing in-session -- four catalog policies had asked for this since August. Two surfaces
  now emit, because one of them has a hard ceiling:
  - **Write path.** A pre-tool hook needs a *matcher*, and agentseam records a `tools.write`
    vocabulary for exactly two of ten wired vendors (`claude_code`, `gemini_cli`). Inventing
    one would gate a tool name nobody verified, so the other eight get no fragment and keep
    exactly the coverage they had (`vendors.write_matcher`, `_gate_fragments`,
    `pretooluse-write.json`; the claude installer glob widens to `pretooluse*.json`).
  - **`stop`, a new surface** (`Surface.STOP`), the end-of-turn hook: it is handed nothing and
    reads the worktree, so it sees what a pre-tool hook structurally cannot -- a heredoc or a
    redirect carries no file argument -- and takes no matcher, so it wires six vendors where
    the write path wires two. Membership is derived from `matrix.can_block(vendor, STOP)`
    (`levels.STOP_TODAY`, `vendors.stop_vendors`), never listed: cursor, grok and windsurf are
    `detect` and excluded; copilot/vscode can refuse a turn but are held back because their
    hooks live in chock's own `.github/hooks/chock.json` in a shape witnessed for the pre-tool
    key alone (`vendors.AGENT_HOOKS_VENDORS`, an install cap beside `repo_wirable`).
  - **`stop` is credited with no coverage**, enforced rather than promised: every tool call in
    the turn has already run by the time it fires, and a crash or a kill ends the turn without
    it. `UNCREDITED_SURFACES` holds it and `coverage_cell` subtracts it before grading; two
    parametrised tests assert adding `stop` moves no cell on any agent. `INSTALLED_SURFACES`,
    the coverage table, the README caveat and the fan-out figure all change together with the
    backstop wording attached.
  - The claude installer's settings file now takes two event keys, so `hooks/in_agent_merged.py`
    splits out of `in_agent_install.py` with a per-event `Wiring`; `docs/coverage-levels.md`
    splits out of `enforcement-surfaces.md` -- both at the 300-line budget. `Surface` moves to
    the leaf `compile/surface_kinds.py`, cutting the import cycle CodeQL found instead of
    deferring it; `test_no_import_cycles.py` restores both cut edges to prove the checker sees
    one. `gen_brand_assets.py` and `make_surfaces.py` derive their counts and rows from the
    package, so a ninth surface moved the picture and its alt text in the same commit.

- **The gate runner judges a write, at both agent events, and the vendored runtime can run a
  compiled gate** (#143). `WriteContext(GateContext)` answers `staged_paths`/`staged_blob`/
  `added_lines` from a `{"writes": {path: text}}` document on stdin instead of the index;
  `AGENT_EVENTS = ("pre-tool-use", "stop")` both map to the policy's own `tool_use` word;
  `WRITE_PATH_KINDS` names the one kind a write can answer (`content_regex`) and the runner
  refuses the rest at these events rather than reporting an allow it never made. The stdlib-only
  `gate/write_gate.py` is extracted into every per-agent runtime beside `guard_runner`: it finds
  the gate's runner by fixed depth (never by walking up into another repository's `.chock`),
  reads the tool call's own text at `pre_tool` and the worktree at `stop`, guards
  `stop_hook_active` re-entry, and refuses rather than allowing when the runner is missing or
  errors. Runtime goldens regenerated for all ten vendors; the diff is purely additive.

- **`applies_to.paths` bounds a compiled gate's reach** (#142). A policy's declared
  `applies_to.paths` rides into `gate.json` beside `params` as `paths`, and `GateContext`
  filters `staged_paths` through `fnmatch.fnmatchcase` (`*` crosses `/`, so
  `.github/workflows/*` covers nested files). A gate with no scope sees every changed file, as
  every gate did before. This is what keeps an in-session gate off files a policy was never
  about: a pattern for `uses: x@v1` must not refuse the README that documents how to pin an
  action.

- **Guards can ask.** A pre-tool guard that exits **3** holds the command for the user's
  confirmation, and its first output line is the prompt they see (`gate/guard_runner.py`,
  `GUARD_ASK_EXIT`). Until now a guard had two answers, exit 1 to refuse and exit 0 to stay
  silent, and every other exit was read as "the guard did not complete" and turned into an ask
  that says only "could not check". A policy whose table has a *confirm* column (rm -rf on a
  relative path, `git reset --hard`, `docker system prune`) had to refuse outright or stay
  quiet. The client outcome is unchanged on every vendor -- `escalate`, degraded as agentseam
  records -- so the crash path keeps its safety and only the reason text moves. The eval
  replayer observes it as `ask` and a case may `expect: ask` (`eval.schema.json`); the
  gate-events log records `"verdict": "ask"`. The runtime goldens are regenerated for the
  handler change. The fail-to-ask suite's crash fixture moves from exit 3 to exit 4.

- **Scaffold: the doc boundary `chock init` writes now matches this repo's own.** `4e85f97`
  renamed `never_read` to `read_on_demand` in this repo's `AGENTS.md` and in the per-agent
  wrapper text `scaffold/adapters.py` emits, but not in the `AGENTS.md` and `docs/README.md`
  templates `chock init` writes into an adopter's repo. One `init` therefore produced a
  `CLAUDE.md` saying "read `README.md` and `docs/` only when the task is to change them", an
  `AGENTS.md` saying `never_read`, and a `docs/README.md` saying "Agents must not read files
  here" -- and `AGENTS.md`, being the declared source of truth, is the one that wins. Both
  templates now carry the on-demand wording with the reason beside it, and the installed tree
  under `.agents/skills/` was regenerated with `chock install-skills .`.

- **CI/docs: launch prep -- smaller hero GIF, no star history, split workflows.**
  `docs/assets/demo.gif` recompressed with gifsicle (2.37 MB -> 955 KB) for mobile,
  verified legible at the 760px width the README renders at; the README's Star history
  section is removed for now (the owner restores it after launch). `render-demo.yml`
  is renamed to `demo-gif.yml` and gains a `push`-on-`docs/assets/demo.tape` trigger
  (any branch but `main`) that commits the regenerated GIF back to that branch, so a
  tape change carries its GIF into the same pull request; the `workflow_dispatch` path
  is unchanged. The `quickstart` job moves out of `ci.yml` into its own
  `.github/workflows/quickstart.yml`, which also generates and diff-checks the
  committed `docs/quickstart.sh` against the README's Quick start block.

- **Docs: rebuilt the README as a landing page.** Shared section order (Quick start · What you
  get · How it works · Author your own policy · Supported agents · For open-source maintainers ·
  Contributing · Part of open-coder-ai · Security · License), the Why/Roadmap/doc-index prose
  moved verbatim to `docs/why.md` and `docs/roadmap.md`, the hero GIF re-recorded as the
  `scan-secrets` demo, and the Quick start block now runs for real in CI
  (`tools/quickstart_block.py` + the `quickstart` job in `ci.yml`).

- **Added `chock plugin build --policy` and `--out`** (#12). `--policy <id>` (repeatable) builds
  only the named policies, matched by manifest `id` or directory name -- the same rule
  `toggles._find_policy_manifest` uses, not a third one -- instead of always rebuilding every
  policy under `--policies-dir`; an id that matches nothing exits non-zero naming it, rather than
  printing `Packaged 0 policies` and exiting 0. `--out <path>` writes that one policy's plugin
  directly to `<path>` instead of `<out-dir>/<format>/<id>/`; it is an argparse error with any
  count of `--policy` other than exactly one. Both flags are respected by `--check`. A
  `--policy`-narrowed build also no longer treats every other policy's package under `--out-dir`
  as stale and deletes it -- staleness can only be judged against the full policy set, so that
  cleanup pass now runs only on an unfiltered build.

- **Fixed: `chock sync` doubled `PreToolUse`/`SessionStart`/Cursor entries in a repo whose
  committed config predated the per-vendor `.chock/bin/` runtime split** (#84). Ownership of a
  hook entry was decided by matching the *current* runtime filename only
  (`.chock/bin/claude_code.py`, `.chock/bin/cursor.py`); an entry still pointing at
  `.chock/bin/pretooluse.py` or `.chock/bin/sessionstart.py` -- names chock wrote before that
  split -- was not recognised as chock's own, so it was kept and a fresh, current-named entry
  was appended beside it. `runtime_vendor.owned_markers()` now also matches every basename in
  the new `chock.hooks.data/legacy_runtime_basenames.json`, so a legacy entry is replaced in
  place instead of doubled. An explicit list, not a `.chock/bin/` prefix match, so a script an
  adopter happens to keep in that directory is never claimed as chock's. `in_agent_install.py`
  and `sessionstart_install.py` both use it. Added `tests/test_sync_legacy_runtime_names.py`.

- **Added `chock eval export --format context-report`**, moving chock's knowledge of its own
  policy format (which eval cases have no `execute` block, and how a policy's rule text renders
  for an agent) into chock as an exporter, so `open-coder-ai/context-report` can measure whether
  a policy's ambient rule changes agent behaviour without chock depending on it. Writes one
  `subjects/<id>.md` per policy via `chock.compile.emitters.advisory.advisory_lines` (the same
  function the ambient/plugin emitters use, never re-derived), one `claude plugin eval` case
  directory per tier-3 case tagged `rule:<id>`, and a `run.json` run manifest (`models`/`judge`
  left for the caller to fill in). A policy with no tier-3 cases is skipped with a one-line
  notice; the pre-`suite:` `eval_suite:`/`test_cases:` shape is a distinct, named error. See
  [`docs/cli-reference.md`](docs/cli-reference.md#eval-export--hand-tier-3-cases-to-context-report).

- **SEC-3 named a field/value pair the schema cannot express; corrected, and the class closed**
  (`chock-g1`). `spec/policy-spec.md` §10 required `gate.message` "for every hook with
  `action: block` or `action: verify`". `manifest.hook.json`'s `gate.action` is a `const: block` --
  it has never accepted `verify`. The `advise`/`verify`/`block` distinction belongs to
  `enforcement`, a different field (EFF-1), and no hook has ever used `verify` there either. The
  spec's conditional was also *weaker* than what is enforced: `message` sits in `gate.required`
  under `additionalProperties: false`, so it is required whenever a `gate` is declared, full stop.
  SEC-3 now says that. Adds `tests/test_spec_field_values.py`, which extracts every
  `` `field: value` `` the spec asserts and checks it against the schema that owns the field, so
  prose cannot again claim a value no artifact could carry. Found by
  `chock check --only mechanisms` (#112) while verifying SEC-3's mechanism, and recorded rather
  than fixed there because it changes what a check enforces.

- **CI now runs `mechanisms` and `conflicts`, and a test keeps that list honest** (`chock-g1`).
  `.github/workflows/ci.yml` runs each sub-check as its own `chock check --only <x>` step rather
  than the umbrella `chock check`, so the two most recently added checks -- `mechanisms` and
  `conflicts` (AMB-2) -- were in `lifecycle.py`'s `CHECKS` but had no CI step, and therefore
  gated nothing on a pull request. Added both steps, and
  `test_every_lifecycle_check_has_its_own_ci_step` so the next check added to `CHECKS` fails the
  suite until it is listed. The gap is the same shape as the one `mechanisms` itself was built to
  catch: a control that runs somewhere is not a control that runs where the ledger says it does.

- **Added `chock check --only mechanisms`, a matrix-vs-code check** (`chock-g1`). Three rows in
  `spec/enforcement-matrix.md` were found, in one day, whose claim outran its implementation --
  every one by accident, none by a standing check
  (`discovery/2026-09-04-enforcement-matrix-audit.md` in org-plan). The existing `matrix`
  sub-check only asserted that every invariant ID *appears*; presence is not the same as being
  real. `mechanisms` (`chock.validation.checks_matrix_mechanisms`) parses every row naming a
  `` `function()` `` mechanism and, via AST over `src/`, verifies: the function is defined; it is
  invoked on the `engine` (`chock validate`) or `lifecycle` (`chock check`-only sub-check) dispatch
  path -- both, since checking one only is how the audit produced its own false positives, e.g.
  `check_ambient_conflicts` is lifecycle-only and invisible from `engine.py` alone; and it can
  emit the severity the row claims, by walking the (transitive) call graph for literal
  `"error"`/`"warning"`/`"info"` findings, or treating a bare CLI entrypoint's nonzero exit as
  `error`-equivalent (it has no other vocabulary). A row that cannot be made true this way is not
  weakened to pass: it is marked `unautomated` (no code path) or `eval` (enforced by the eval
  suite instead), and the check skips it knowingly -- reported as an `info` finding, not silently.
  Wired into `chock check` beside `matrix` in `lifecycle.py`'s `CHECKS`.
  **Also repoints SEC-7** (a repointing, not a redesign -- the record's invariant, "the compiled
  ambient surface is what policies produce, nobody hand-edits it," was already enforced,
  blocking, by `chock check --only index` when `AGENTS.md` became a pointer; the row just named the
  wrong mechanism): SEC-7 now names `chock check --only index` (`cmd_refresh()`, on the `lifecycle`
  path) instead of `check_ambient_rule_blocks()`, which is a secondary, warning-level helper and
  was never a byte-match -- every one of its findings is `"warning"`, so it structurally could
  not fail a build. **Also fixes SEC-4, SEC-1, SEC-2, SEC-6, INT-1, INT-2** to name the real
  functions that enforce them (`_scan_text_surfaces`, `check_security_baseline`,
  `check_eval_first`, `validate_yaml_against_schema`) instead of prose with no `function()`
  the check could verify, and marks **TPL-1 and SCH-1 `unautomated`**: no code compares the
  template mirror or re-derives the installed schema copy, so their previous `warning`/`error`
  severities were claims nothing could ever produce. Every row now carries a `Dispatch` column
  (`engine`/`lifecycle`/`n/a`) recording which path enforces it, removing the ambiguity that
  produced the audit's own false positives. Also fixes an unescaped `|` in DET-1's Check column
  (`code|hybrid`, a pre-existing markdown-table bug this check's row parser exposed -- it split
  the row into a bogus extra column) and teaches the row parser to respect `\|`-escaped pipes
  already in use elsewhere in the file (e.g. EFF-1's `verify\|block`).
- **Added AMB-2, deterministic conflict detection over the compiled ambient rule surface**
  (`chock-g1`). `chock sync` compiles every enabled policy's rule into one attention surface
  (`.agents/policies/INDEX.md`, the file `AGENTS.md` points agents to read -- see the AMB-1
  correction below); nobody reviews those independently authored policies together, so a
  contradiction there is worse than a missing rule, because the agent silently picks one and
  neither is enforced. Arbiter ([arXiv:2603.08993](https://arxiv.org/abs/2603.08993)) finds
  that the agent that resolves instruction conflicts cannot be the agent that detects them --
  detection needs a different vantage point -- so this is not a model-based check: it is a new
  parser (`chock.validation.ambient_parser`) over the compiled key/value DSL, retaining which
  policy emitted each line, and a new check (`chock.validation.checks_conflicts`) doing set
  arithmetic over a closed, catalog-derived verb vocabulary (`never`/`block` vs.
  `prefer`/`require_approval`). Flags, as errors naming both policies and both lines: direct
  contradictions, modality conflicts, and scope overlaps (an `outer(paths): verb(target)` call
  flattened into per-path synthetic clauses, so a path claimed by two policies with opposing
  verdicts falls out of the same mechanism). Redundant or shadowed rules are a warning naming
  their token cost against the AMB-1 budget. A declared, reviewed override
  (`# chock: conflict-reviewed <key>` in a policy's `rule.text`) suppresses exactly that
  finding. New invariant AMB-2 in `spec/enforcement-matrix.md` and `spec/policy-spec.md` §16,
  and `chock check --only conflicts` for the authoring loop.
  **Also fixes an AMB-1 discrepancy**: the matrix and `spec/policy-spec.md` described AMB-1 as
  measuring `chock:rules` blocks inlined in `AGENTS.md`. That architecture no longer exists --
  `test_ambient_wiring.py::test_this_repo_carries_no_inlined_blocks` asserts `AGENTS.md` never
  carries per-policy blocks at all, only a pointer to `.agents/policies/INDEX.md`. The
  implementation (`check_ambient_token_budget()`, which reads `INDEX.md`) was already correct;
  the docs were stale. Corrected, not rearchitected.
- **Added `chock review require --base <ref>` and the `require-review-evidence` catalog policy**
  (`chock-g1`), closing the two holes left in `chock review`: a contributor could name a trivial
  subset of checks and have it verify cleanly (H1), and "evidence holds" was never the same claim
  as "the checks passed" (H2). `emit` now records a `command_set_hash` over the repository's
  `required_checks`, resolved to their actual registry commands; `require` recomputes that hash
  from repo config -- never from the evidence -- and rejects any mismatch, catching a shrunk set
  or a redefined check, not just an omission. New `chock.review.attestation_floor` and
  `applies_to` config. `require` runs as its own CI step via `action.yml`, not a compiled
  git-hook or ci-gate, because it depends on `chock.review` and the vendored gate runner must stay
  stdlib-only. Documents the branch-protection gap: `ci-gate`'s "un-bypassable" claim rests on a
  server-side required-status-check setting nothing in the repository can edit
  (`docs/adopting.md#the-branch-protection-gap`). Re-derives the mechanism *Proof-or-Stop: Don't
  Trust the Agent, Trust the Evidence* ([arXiv:2607.14890](https://arxiv.org/abs/2607.14890))
  already publishes, for chock's anonymous-fork threat model. Coverage row:
  `enforced-in-ci` -- re-derives claimed checks, does not deepen review.
- **Added the `test_integrity` gate kind, closing the `agentic-risk-coverage.md` row on an
  agent deleting tests or assertions to get green** (catalog policy `test-integrity`,
  `chock-g1`). Blocks a deleted test file, a net loss of assertions across the whole
  change, and a vacuous assertion (`assert True`, `expect(true)`) added in its place;
  `chock: test-removal-reviewed` on the removing line is the reviewed escape hatch.
  Declarative (`hook.gate` in `manifest.yaml`), `enforced-at-commit` with the `ci-gate`
  backstop so it holds for an inbound contributor whose agent never ran a local hook. The
  coverage row moves from `advisory` to `enforced-at-commit`.
- **Fixed a dead `import shutil` in every vendored runtime bundle except `claude_code`'s.**
  `chock.gate.runtime_bundle.render()` spliced its fixed `_chock_`-renamed stdlib import
  block into every agent's bundle regardless of which of those names the assembled handler
  actually used -- `shutil` is only referenced by `sessionstart`, extracted for
  `claude_code` alone, so every other vendor's `.chock/bin/<agent>.py` carried an unused
  import (flagged by CodeQL in every adopter that compiles the full vendor set, e.g.
  chock-catalog#56). `render()` now filters the import block per agent against what its
  handler source actually references. Runtime goldens regenerated; only the dead import
  line moved, confirmed by diff.

## 0.8.0 — Derive from agentseam's vendor config; externalize templates; adopt the Sonar/Checkstyle/FindBugs lint bar

- **Adopted the Sonar/Checkstyle/FindBugs-class ruff rule bar** (owner standard,
  `plan/coding-standards.md` §3) across `src/`: `C90 N PLR PLW PLC ERA T201 ARG RET SIM
  PIE FBT A B S BLE TRY RUF`, with mccabe max-complexity 10 and pylint max-args 5 /
  max-branches 12 / max-returns 6 / max-statements 50. Fixed the measured `src/` baseline
  category by category in bisectable commits -- mechanical/safe, magic values plus a new
  literal-duplication guard (`tools/check_literal_duplication.py`), exception hygiene,
  boolean traps (keyword-only, including the vendored gate runtime), unused arguments,
  asserts, subprocess hardening, 65 of 71 lazy imports hoisted to module top (6 kept lazy
  for documented reasons), and `print` centralized into a new `chock/output.py`
  `warn`/`error` surface for the 31 call sites that matched its convention (the ~183
  genuine CLI/render call sites are per-file-ignored). Complexity splits (37 findings
  across 21 functions) are deliberately deferred to a follow-up wave via scoped
  `TODO(lint-adoption)` per-file-ignores, never a blanket one. No behaviour change: full
  suite, `chock check`, `sync --check`, the acceptance suite, and a full before/after
  artifact diff all pass unchanged; the standard is recorded in `AGENTS.md`.
- **Emitted-artifact templates move out of Python source into template files, and the
  CLI command table becomes data** (owner standard `externalize, don't hardcode`,
  `plan/coding-standards.md` §2). Every non-Python template previously held as a Python
  string literal -- the CI-gate step and git-hook shim (`compile/emitters/ci.py`,
  `git_hook.py`), the in-agent bash/PowerShell one-liners (`in_agent.py`), the git-hook
  dispatcher and wrapper scripts (`hooks/installers.py`), the scaffolded CI workflow and
  config-file scaffolds (`scaffold/install_ci.py`, `templates.py`, `agents_md.py`), and
  the vendored-runtime Python-source fragments (`gate/runtime_bundle.py`, as `.py.tmpl`)
  -- now lives under each package's own `data/` directory, loaded via
  `chock.resources.package_data_dir` and rendered with `__TOKEN__` + `str.replace` (never
  `.format()`), so every template file is valid in its own language as committed and CI
  lints it that way (`shellcheck`, `actionlint`). Emitted bytes are unchanged: proven by
  the existing emitter-stability goldens, new token round-trip tests
  (`tests/test_template_tokens.py`), and this repo's own `chock sync --check` staying
  clean. `cli.py`'s `COMMANDS` table (name -> module/help/alias) moves to
  `data/commands.json`, read at import time; `chock --help` output is unchanged
  (`tests/test_commands_data.py` goldens it). New package-data and PyInstaller
  (`collect_data_files`) coverage tests guard every new `data/` directory. AGENTS.md
  gains a compact `externalized_text` hard rule recording the standard.

- **In-agent membership derives from agentseam's capability matrix, and the surface
  extends to seven new vendors** (design C3, `docs/design/derive-from-vendor-config.md`).
  `IN_AGENT_TODAY`, `SURFACE_AGENTS`, `RUNTIME_AGENTS` and `VENDORED_RUNTIMES` stop being
  hand lists: membership is `matrix.can_block(V, PRE_TOOL)` capped by what the repo-scoped
  installer may touch (a repo-relative JSON config), computed in `chock.vendors`.
  antigravity, codex_cli (repo-level, beside its existing plugin store), devin, gemini_cli,
  grok, tabnine and windsurf now get per-policy pre-tool fragments rendered by agentseam's
  own `hook_config` (`compile/emitters/in_agent.py`), one shape-agnostic config-merge
  installer (`hooks/in_agent_generic.py`: strip-ours/deep-merge keyed on the vendored
  runtime path, interpreter baking as before), and vendored runtimes from `bundle()`.
  junie and kimi_code can block per the matrix but their recorded hook configs are
  home-anchored (`~/.junie/...`, `~/.kimi-code/config.toml` -- TOML at that), outside what
  `chock sync --repo` may write, so they stay advisory-only; a pinned test fails the day
  upstream records repo-level JSON configs for them. junie (absent from chock entirely
  before) joins the alias table, advisory surfaces and both published matrices. Day-one
  coverage for every new vendor is the matrix word under its per-claim basis cap --
  `best-effort (vendor-docs|vendor-source|third-party-install|live-run-partial)`,
  `witnessed: false` everywhere (no live run exists) -- and the four previously enforced
  vendors' artifacts are byte-identical (before/after tree diff; only new-vendor
  coverage cells moved). New evidence: six `honours_ask` claim rows tested against the
  bundled runtimes (`block` and `exit-2` join the wire-verdict vocabulary for
  devin's spelling and windsurf's G5 exit-code grammar). New goldens: per-vendor fragment
  fixtures in the emitter-stability tree and frozen per-vendor runtime bytes
  (`tests/fixtures/runtime_goldens/`, regenerated only via `CHOCK_REGEN_GOLDENS=1`).
  Fragment commands for the new vendors use repo-relative paths -- no repo-root token is
  recorded upstream for them (the `${CLAUDE_PROJECT_DIR}` gap, filed) -- so the hooks
  resolve where the vendor runs them from the repo root, and installs stay unwitnessed
  best-effort claims until a real client run lands in the witness ledger.

- **Per-vendor wire facts are now reads of agentseam 0.2.0's vendor config, and the vendor
  emitters/installers collapse into one of each.** Config paths (`.claude/settings.json`,
  `.cursor/hooks.json`, the `.github/hooks/` directory), pre-tool event spellings
  (`PreToolUse`, `beforeShellExecution`), the cursor `version: 1` envelope, the SessionStart
  event name, and the Claude shell matcher (`Bash`, from `tools.shell`) come from
  `agentseam.vendor_config` / `agentseam.adapters` through `chock.vendors`, so those facts
  are recorded once, upstream. The two vendor emitters (`claude_pretooluse`, `agent_hooks`)
  become one `compile/emitters/in_agent.py`; the three installers (`pretooluse_install`,
  `cursor_install`, `agenthooks_install`) become one `hooks/in_agent_install.py` with the
  per-vendor differences reduced to a small wiring table; the plugin packagers render their
  hooks files through the same two shape builders. **Emitted bytes are unchanged** -- proven
  by a full before/after build of every artifact (compiled fragments, installed configs,
  vendored runtimes, all five plugin formats, marketplace index): 450/450 files sha256-equal.
  Three witnessed facts stay chock-recorded because agentseam 0.2.0 disagrees or records
  nothing: the agent-hooks `preToolUse` spelling and entry keys (live deny witnessed;
  upstream says `PreToolUse` + `{type, command, windows}`), the agent-hooks shell matcher,
  and the `${CLAUDE_PROJECT_DIR}` token (no schema field). `tests/test_vendor_wire_facts.py`
  binds each override to its witness row and to the upstream value it disagrees with, so the
  moment upstream ingests the witnessed shape the suite says "delete the override and
  derive". Cursor's `failClosed` stays unset: agentseam's accessor exists (`fail_closed`),
  but flipping it is an enforcement-behaviour change that needs an owner decision and a
  witnessed run, and a test now pins that no cursor wire byte carries the flag.

- **agentseam 0.2.0, and the claim table now separates wire words from semantics.** The
  dependency pin moves from 0.1.1 to 0.2.0 (the post-ACS release: canonical outcome
  `escalate`, `ask` kept only as a deprecated alias). Under 0.1.1 chock's claim table
  validated its `verdict` field against agentseam's canonical constants and derived the
  fail-to-ask lift by `verdict == ASK` -- correct only because canonical and wire words
  coincided. Each `src/chock/data/claims.json` row now records BOTH the word witnessed on
  the vendor's wire (`verdict`, validated against a chock-owned wire vocabulary that a
  live-runtime test recomputes from fixtures) and an explicit `honours` boolean; the lift
  derives from `honours` alone, and a mutation test pins that equality with any verdict
  constant fails. The vendored runtimes speak agentseam's canonical words
  (`guard_runner.VERDICT_ESCALATE`, `Decision.escalate`) and every runtime fixture runs
  with `-W error::DeprecationWarning`, so a deprecated spelling cannot ship silently.
  No behavior change: a crashed guard still asks where it asked and codex still gets its
  deny, and no coverage word moves.

- **Coverage cells now carry their evidence, and a witness ledger replaces hand-asserted
  posture prose.** Each `.chock/coverage.json` cell is `{level, basis, witnessed}` rather than
  a bare word, and every report prints the pair -- `best-effort (live-run)`. The level is
  `min(matrix word, cap(weakest basis the grade rests on))`, so a strong word can never sit on
  weak evidence: `vendor-docs` backs `best-effort` at most, `inherited` backs nothing
  reportable. **No day-one word changes** -- every basis chock grades on today clears its cap;
  the cap's bite is the future case. Evidence is a ceiling, never a source: capability is read
  from `agentseam.matrix` alone, so no evidence record can grant a gate a matrix row denies.
  chock's own live observations move out of the packagers' prose into
  `src/chock/data/witnesses.json` (`{agent, surface, client, date, method}`, partial rows
  refused at load), and the "witnessed blocking on ..." phrase in a package posture is now
  rendered from that row -- delete the row and the claim disappears with it. Cursor's posture
  therefore names the client and date it was witnessed on instead of "a real install".
  `tested` (our suite against our runtime, `src/chock/data/claims.json`) stays distinct from
  `witnessed`: the `fail-to-ask` lift now requires a TESTED honours-ask claim naming the
  fixture that proves it, which is also the table the runtime test parametrizes over, so a
  claim cannot be edited up without that test failing.

- **Runtime: a guard that RAN and could not decide now asks for confirmation instead of
  allowing silently.** `gate.guard_runner` had five "could not determine" paths and answered
  all five the same way -- allow, with a line on stderr the agent sees and the developer
  usually does not. Two of them are now an `ask`: the guard crashed (any exit code that is
  neither 0 nor 1) and the guard hit its 30-second timeout. Both mean the control was
  installed, reachable and runnable and still produced no answer, which is anomalous rather
  than routine.
  The other three still allow, deliberately: a command POSIX `shlex` will not tokenize is
  common and usually benign, an empty command has nothing to check, and a machine with no
  usable `bash` is uniform across every command rather than a fact about this one. Oversight
  capacity is finite, and a control that prompts on all five would train a developer to click
  through the prompts that matter.
  What an `ask` becomes is per-client and no client turns it into a silent allow: Claude Code
  and VS Code agent mode prompt (VS Code's `ask` overrides its own auto-approve), Cursor's
  `beforeShellExecution` honours `permission: "ask"`, and Codex CLI -- whose parser rejects
  `ask` outright and then fails open on the response it rejected -- gets a deny instead. The
  per-client evidence is cited to vendor source and vendor docs at named refs in
  `docs/enforcement-surfaces.md`.
  **No coverage grade moves.** A control is only as strong as its worst degradation and three
  paths still allow. The plugin descriptions, the marketplace README text and
  `docs/enforcement-surfaces.md` are corrected to state the split rather than a flat
  "fails open"; `gate.guard_runner.evaluate` now returns `(outcome, reason)` or `None`.

- **Fixed: a guard that timed out wrote the command it was gating -- credentials included
  -- to stderr.** `subprocess.TimeoutExpired.__str__` embeds the argv it was given, which
  for `gate.guard_runner.run_guard` is bash, the guard script, and every token of the
  command. Printing it reached the agent's own transcript, which is exactly what the same
  function's parse-failure branch and `log_outcome` both refuse to do, and for the same
  reason: commands routinely carry bearer tokens and passwords. The timeout branch now
  reports the timeout alone. `OSError` and `UnicodeError` keep their detail -- those name
  the interpreter and an offset, not the command.
- **Coverage taxonomy: a fourth in-agent level, `fail-to-ask`, and an ordering.** The
  vocabulary graded on one axis -- what the HOST does when our hook never runs -- so a
  control that degrades to silently allowing and one that degrades to prompting a human
  both read `best-effort`. Those are not the same promise, and a grading layer that cannot
  rank a control above ours is not measuring anything. The grade is now derived from two
  inputs: the host's block behaviour and fail mode (agentseam's matrix) and the control's
  own degradation (`compile.levels.CONTROL_DEGRADES_TO`). `compile.levels.level_rank`
  orders the in-agent ladder (`none` < `detect` < `best-effort` < `fail-to-ask` <
  `enforceable` < `enforced`) and deliberately refuses to rank `enforced-at-commit`,
  `advisory` and `disabled` against it -- different mechanisms, no honest common scale.
  **No existing grade changed**, and none moves with the ask above either: a mixed control
  is declared at its weakest path, and three of the guard's five undecided paths still
  allow, so `pre-tool-use` and `agent-hooks` stay at `best-effort`. The ladder carries a
  word for something chock does not fully do, which is the point.
- **Docs: stale enforcement grades corrected.** `docs/agentic-risk-coverage.md`,
  `docs/concepts.md`, `docs/architecture.md` and `docs/compatibility.md` still published
  `enforced` for an installed in-agent control and `unsupported` for the empty verdict --
  both superseded by 0.7.0's finer vocabulary and neither checked by anything. The level
  table in `docs/enforcement-surfaces.md` and its ordering are now bound to
  `compile.levels` by `tests/test_surface_doc_matches_code.py`, so this class of drift
  fails a test instead of aging in place.
- **Internal: the level vocabulary moved to `chock.compile.levels`.** `surfaces.py` says
  which surfaces exist per agent; how strong a control on one of them is, is a different
  question and now a different module.
- **Packaging: every published plugin package now carries its own `LICENSE`.** The
  distribution repos hold a licence at the root only, so a plugin directory copied out of one
  arrived with no terms attached. The notice is derived entirely from the policy's own
  `provenance` -- licence from `license`, holder from `author`, year from `created_at` (or
  `updated_at`) -- never from this project's own `LICENSE`, because `chock plugin build` runs
  on anybody's policies and stamping open-coder-ai's copyright into a third party's package
  would be a false claim in the one file where it matters. Nothing is written when the notice
  cannot be derived (a licence whose text chock does not ship, or no year): a missing
  `LICENSE` is a visible gap, an invented one is not. Emitted for `claude`, `codex`,
  `cursor`, `copilot`, and for `agent-plugins` when it builds into a distribution directory
  -- never for the in-place `agent-plugins` build, whose target is the adopter's own
  `.agents/policies/<id>/`.
- **Packaging: the Codex manifest gains its `interface` block.** `.codex-plugin/plugin.json`
  now carries `interface{displayName, shortDescription, composerIcon}`, which directory
  listings render and score. Every field is derived: `displayName` from the policy's own
  `name`, `shortDescription` from the first sentence of its description (the full ones run
  past 900 characters, and the manifest `description` additionally carries the posture
  suffix, which is an enforcement claim rather than a summary), and `composerIcon` from the
  icon this emitter now writes into the package at `assets/icon.svg`. No other field in the
  block has a source in a policy manifest, so none is emitted.
- **Packaging: the emitted icon ships as package data.** `chock/plugin/data/icon.svg`,
  byte-identical to `docs/assets/logo.svg` and 512x512 by its viewBox, pinned in both
  directions by tests -- against the logo it was copied from, and against the built wheel,
  because `docs/` is not in the wheel and package data that is not declared silently is not
  either.
- **Internal: `chock/plugin/listing.py`.** What a listing needs from a package (icon,
  licence, display metadata) is a different question from what a client needs to load it, and
  `build.py` and `codex.py` were both over the 300-line review budget with the two mixed.

## 0.7.0 — Migrate primitives-generation to agentseam

BREAKING-ISH: chock's file layout, coverage vocabulary, and vendored runtime bytes all
change. `agentseam==0.1.0` is a real dependency (staged, not yet published — CI on this
change stays red by design until go-live; see the PR). Every adopter's next `chock sync`
rewrites `.chock/bin/`, `.claude/settings.json`, `.cursor/hooks.json`, and most per-agent
instruction files; some previously-written instruction files (for agents that read
`AGENTS.md` natively) are deleted outright, and `coverage.json` re-grades several
enforcement claims to a more honest, finer-grained word. All five migration-map axes land
in this release (owner decision #7, "Option B"); the full accounting is in the wave's
report, `plan/spine-a/reports/w7.md` on `open-coder-ai/org-plan` (private).

- **Runtime: vendored PreToolUse/SessionStart runners are now agentseam's bundle, not a
  hand-written cross-vendor adapter.** `.chock/bin/pretooluse.py` and
  `.chock/bin/sessionstart.py` are gone, replaced by `.chock/bin/claude_code.py`,
  `.chock/bin/cursor.py`, and `.chock/bin/vscode_copilot.py` — one self-contained,
  stdlib-only file per agent (`agentseam.bundler.bundle()` plus chock's own guard-running
  handler spliced in, see `gate/runtime_bundle.py`), instead of one file that sniffed which
  vendor sent a payload by its shape. Claude Code's deny now rides entirely in the JSON
  response body on a clean exit rather than exit code 2 — a deliberate, verified
  improvement (avoids a PowerShell-wrapper exit-code collapse and a command-line leak into
  the UI on some vendors), not a regression. Plugin packages (`chock plugin build` for
  claude/cursor/copilot/codex) ship the matching per-agent runtime instead of a shared one.
- **Runtime: `installed_*_policy_ids` keeps its content-comparison identity, verified
  against agentseam's own new opt-in mode.** agentseam's `install()`/`installed()` gained a
  content-comparison mode this wave (built by a prior worker specifically so a
  multi-fragment consumer like chock would not have to keep re-deriving it). chock's own
  three `installed_*_policy_ids` functions keep their existing, already-correct
  content-comparison logic rather than delegating to it: agentseam's mode does an exact
  string compare with no hook for machine-independent normalization, and chock's committed
  `.claude/settings.json` must compare equal across machines with different baked
  interpreter paths — delegating would have reintroduced the exact cross-machine
  coverage-flip bug `_normalize_fragment` exists to prevent. The required behavior (a
  guard's compiled fragment changing drops its installed claim) is intact and tested.
- **Permissions: `claude_managed.py` is unchanged, on verified evidence.** Checked directly
  against Claude Code's own documentation (`code.claude.com/docs/en/permissions`, read
  2026-08-29): permission rules cannot match a tool's content field at all — the docs name
  this explicitly and say Claude Code rejects an attempt to do so at parse time — and a
  request for regex/content matching there was closed "not planned" upstream
  (`anthropics/claude-code#37509`). `scan-secrets`'s regex-based managed-setting fragment
  has no equivalent in `agentseam.permissions.plan()`'s model and none is being forced
  through; no protection changes.
- **Instructions: whole-file branded templates are gone, replaced by agentseam's
  marker-block / shared-file model (owner decision #8).** Most agents chock scaffolds for
  read `AGENTS.md` natively (`agentseam.instructions.reads_shared()`) and now get no
  dedicated file at all: `.cursor/rules/*.mdc`, `.cursorrules`, `.windsurf/rules/*.md`,
  `.windsurfrules`, `codex.md`, `.kimi-code/AGENTS.md`, `.github/copilot-instructions.md`,
  `.gemini/GEMINI.md`, and `.github/agents/*.agent.md` are no longer written — their
  content lives only in `AGENTS.md`'s own managed pointer block. Agents that do not read
  `AGENTS.md` natively (claude, aider, devin, grok, replit, tabnine, antigravity) get a
  marker-delimited block in their own file instead of a whole-file claim, so adopter
  content elsewhere in that file survives untouched — coexistence a whole-file template
  could never offer. Claude Code's own file moves from `.claude/CLAUDE.md` to `CLAUDE.md`
  at the repo root (agentseam's preferred path). Aider is the one exception: agentseam's
  model cannot express `.aider.conf.yml` (a real config file, not a marker-block target),
  so chock still ships it directly alongside the marker block it writes into
  `CONVENTIONS.md`.
- **Coverage: `coverage_level()` adopts agentseam's five-tier vocabulary for in-agent
  surfaces (owner decision #9).** `pre-tool-use`/`agent-hooks`, once installed, no longer
  read a flat `enforced` — they return whichever of `enforced`/`enforceable`/`best-effort`
  the mapped agent's own verified capability row earns
  (`agentseam.matrix.enforcement_level`). claude_code's PreToolUse is FAIL_OPEN, so it now
  reads `best-effort`, never `enforced`; cursor's is FAIL_CONFIGURABLE, so it reads
  `enforceable`. `enforced-at-commit` and `advisory` stay chock's own words for its
  git-hook/CI-gate and ambient-rule surfaces, which are outside agentseam's per-agent-hook
  model; `unsupported` is renamed `none`, agentseam's own word for the same claim. A
  companion `open-coder-ai/chock-catalog` PR re-renders the seven guard-shipping policies'
  docs and coverage matrix to the same honest wording (their own descriptions already said
  "best-effort"; only the machine-readable label was overclaiming).

## 0.6.0 — Agent-hooks `py` fallback and INT-3 verb list

MINOR: the agent-hooks emitter output changes, so an adopter's next `chock sync` /
`chock plugin build` rewrites `.github/hooks/*.json`. No credited enforcement surface
changes — the guard runs the same, just with one more way to find an interpreter.

- **Agent-hooks Bash resolver adds the `py` launcher fallback.** The Bash branch resolved
  `command -v python3 || command -v python`; the PowerShell branch already tried `py`. On a
  Windows checkout where only the `py` launcher is on PATH (no `python3`/`python`), the Bash
  hook exited "no python interpreter found" and the guard failed open. It now also tries
  `py`, matching the PowerShell branch, so the two agree about where enforcement holds.
- **INT-3 recognises `pin` as a verb.** `pin` was missing from the verb-prefix set, so a
  policy id like `pin-github-actions` drew a spurious "does not start with a verb" warning
  even though pinning is exactly what it does. Added `pin`; `block`/`protect`/`scan`/`verify`
  were already there.

## 0.5.0 — Managed-setting and SKILL honesty

MINOR: the Claude managed-setting emitter and the generated SKILL note change, so an
adopter's next `chock sync` / `chock plugin build` rewrites those artifacts. No credited
enforcement surface changes — both are non-credited/advisory outputs being brought into
line with what they can actually deliver (do-not-claim, applied to the emitter itself).

- **`protect-main-branch` managed-setting is now empty.** It previously emitted a
  branch-blind command-text deny (`commit.*\b(main|master)\b`) that missed a plain
  `git commit` on main and false-positived on "main" in a message. A static managed
  setting cannot resolve branch state, so the honest managed-setting for branch
  protection carries no deny — enforcement lives in its git-hook and ci-gate surfaces,
  which do read the branch.
- **`scan-secrets` managed-setting aligned to the gate.** Added `jks|keystore` to the
  credential-file pattern and more high-confidence credential prefixes (xoxb, sk/rk_live,
  sk-ant, AIza, npm_) so the in-session echo is less of a silent subset of the git-hook.
  Kept lookahead-free for cross-client regex-engine safety; the git-hook remains
  authoritative.
- **SKILL advisory note is conditional on artifact.** A `rule` (advise-tier) policy no
  longer claims it "becomes a git hook that exits non-zero" when compiled — it ships rule
  text and stays advisory. Only `hook` policies carry that line; guard-script policies
  still get the enforced note in the per-client plugin formats.

## 0.4.0 — Witnessed enforcement on Cursor and Codex

MINOR: plugin packaging output changes (spec fixes and three new formats), and the
vendored PreToolUse adapter changes -- the deny-dialect and payload-decoding fixes below
mean an adopter's next `chock sync` rewrites it. Every other compiled enforcement
surface is unchanged.

- **Per-vendor marketplace indexing**: `chock marketplace build --tree cursor|codex`
  indexes a vendor's own format tree with the index file its client actually reads --
  Cursor's `.cursor-plugin/marketplace.json` in Cursor's schema, and for Codex the
  legacy `.claude-plugin/marketplace.json` shape it was witnessed consuming from git
  marketplaces -- so each vendor-named distribution repo carries exactly one vendor's
  packages instead of every format tree. Default (`--tree claude`) is byte-unchanged.
- **`cursor` and `codex` plugin formats**: `chock plugin build --format cursor|codex`
  packages a policy for Cursor and OpenAI Codex, with the enforcing hook each vendor
  actually reads. Same guard, same adapter, byte-identical to every other format --
  only the envelope differs. `--format all` now emits five trees.
  - **Cursor** (`.cursor-plugin/plugin.json` + flat `hooks/hooks.json`) subscribes to
    `beforeShellExecution`, the shell-scoped event `chock sync` already installs, so a
    plugin install and a repo install run the identical hook. No `matcher` is emitted:
    under this event the matcher is a regex over the COMMAND TEXT, not a tool name, so
    the other formats' `"Bash"` would match almost nothing and silently disable the
    guard. Cursor ignores Agent Plugins hooks entirely, so this is the only format that
    enforces there.
  - **Codex** (`.codex-plugin/plugin.json` + nested `hooks/hooks.json`) subscribes to
    `PreToolUse` with matcher `Bash` -- Claude's protocol exactly. The legacy
    `.codex-plugin/` manifest is deliberate: Codex's loader DISCARDS hooks from an
    Agent-Plugins-format manifest (`codex-rs/core-plugins/src/loader.rs`), so shipping
    the Copilot package there would install a plugin whose enforcement is deleted at
    load time while its description still claimed it.
- **Codex packages claim witnessed enforcement -- via JSON deny, not exit codes.**
  Probed on a real Codex Desktop install (Windows 11): a trusted PreToolUse hook
  returning the documented exit-2 deny ran the command three times, because Codex wraps
  Windows hook commands in `powershell -Command`, which collapses exit 2 into 1 -- and
  Codex's parser treats that as a failed hook and FAILS OPEN (its only stdout-parsing
  arm is exit 0). With the deny carried in `hookSpecificOutput.permissionDecision` JSON
  on a clean exit, the same command was witnessed BLOCKED (2026-08-24). The adapter now
  speaks that dialect to Codex-shaped payloads (`turn_id` present); Claude Code keeps
  its witnessed exit-2 path. Conditions stated in the package posture: Codex hooks are
  UNTRUSTED on install until a human approves a per-hook trust review, that trust is
  bound to a hash of the hook command so a plugin update silently voids it until
  re-approved, and every hook failure fails open. The emitted hooks.json also carries no
  top-level `description`: Codex < 0.143.0 rejects the whole file over that one key and
  silently drops every hook in it (openai/codex#30397).
- **Cursor packages DO claim enforcement**, witnessed blocking on a real install after the
  two fixes below, with a benign command in the same session still allowed.
- **Two silent fail-opens fixed, both found by probing a real Cursor install** (neither
  is visible in any documentation, and each would have shipped a package that advertised
  enforcement and delivered none):
  - **Payload decoding.** Cursor prefixes its hook payload with a UTF-8 BOM, and
    `sys.stdin.read()` decoded those bytes with the platform locale (cp1252 on Windows),
    turning the BOM into three stray characters. `json.loads` then failed, the adapter
    reported "not checked", and returned 0 -- every command ALLOWED. The payload is now
    read as bytes and decoded `utf-8-sig`, which also stops non-ASCII paths being mangled.
  - **Deny signalling.** Cursor documents exit 2 as "equivalent to returning
    `permission: deny`". For plugin hooks that is false: a hook returning exit 2 with the
    reason on stderr was witnessed NOT blocking -- the command ran. The adapter now also
    emits Cursor's stdout response (`{"permission": "deny", "user_message",
    "agent_message"}`) for Cursor-shaped payloads only; Claude and Copilot still get
    exit 2 with an empty stdout, asserted by test.
  Witnessed blocking on a real Cursor install after both fixes, with a benign command in
  the same session still allowed.
- **A silent guard can no longer become a silent allow**: the PreToolUse adapter now
  guarantees a reason on stderr for every deny. Codex records exit 2 with an empty
  stderr as a FAILED hook ("did not write a blocking reason to stderr",
  `codex-rs/hooks/src/events/pre_tool_use.rs`) and lets the command run, so a guard that
  denied without explaining itself would have enforced nothing there while every other
  client showed a deny. Harmless elsewhere; load-bearing on Codex.
- The marketplace lockfile test now derives its expected tree set from `FORMATS` rather
  than an enumerated list -- the same under-coverage a hand-written list caused once
  before, where a newly added tree escaped the check while it still read as complete.

- **Bundled authoring skills use the same flat metadata**: the five shipped skills
  (chock-init, eval, optimize, policy-init, validate) carried the nested `chock:`
  object the packaged-policy fix removed — two metadata dialects in one project.
  Their frontmatter is now the same flat string map (lists comma-joined, booleans
  as "true"/"false"), and manifest ingestion decodes the typed fields; the derived
  manifests are proven identical. Old nested frontmatter still loads, so
  third-party skills are unaffected.
- **SKILL.md `metadata` spec fix**: the Agent Skills spec (which Agent Plugins 1.0
  defers to for SKILL.md) requires `metadata` to map string keys to string values;
  the packaged skills nested a `chock:` object there, which awesome-copilot's `vally`
  linter rejected ("Metadata values must be strings"). Now a flat map with dotted
  keys (`chock.artifact`, `chock.enforcement`, `chock.coverage_without_chock`) —
  same facts, spec-conformant shape. A parsed-not-substring test pins the constraint.
- **Posture-aware skill frontmatter**: a hook-carrying package's SKILL.md used to
  state `coverage_without_chock: advisory` next to the very hook that enforces —
  one package stating and refuting a claim at once. The frontmatter now swaps the
  advisory claim for the shipped hook's path (`chock.hooks`), the same substitution
  the hook emitters already made in plugin.json and the closing note.
- **`copilot` plugin format**: `chock plugin build --format copilot` emits the Agent
  Plugins 1.0 layout — root `plugin.json`, `skills/` — with the enforcing PreToolUse
  hook under `com.github.copilot/hooks/hooks.json`, the namespace directory VS Code
  documents for Agent Plugins hook bundles and non-Copilot clients must ignore. This
  is the shape spec-validating marketplaces (awesome-copilot) accept; the Claude
  layout, which Copilot also reads, keeps its manifest in `.claude-plugin/` and fails
  their intake. Hook command, adapter and guard are byte-identical to the Claude
  package's (asserted in tests): two formats, one enforcement system. The posture is
  scoped to this format's audience — generic Agent Plugins clients are required to
  ignore `com.github.copilot`, so the description names where the hook enforces
  (documented for VS Code agent mode) and that a namespace-ignoring client gets the
  advisory skill only. Hook-carrying packages replace the `coverage_without_chock`
  extension claim with the hook's location, and the dangling `manifest: manifest.yaml`
  pointer (a file this out-of-place format never ships) is dropped — each package
  carries only claims that are true of it. `--format all` now emits three trees.

## 0.3.0 — Native pre-tool-use for Copilot CLI and VS Code

- **`agent-hooks` enforcement surface**: `chock sync` now writes `.github/hooks/chock.json`,
  the native pre-tool-use hook read by **Copilot CLI and VS Code agent mode**. Both honour
  exit 2 as deny (witnessed blocking on both). The hook resolves its interpreter at run time
  — skipping the Windows Store `python3` alias stub that made hooks error — and finds the
  repo root with `git rev-parse`, so the committed file is portable with no baked path. One
  adapter now parses all three payload shapes (Claude, Cursor, Copilot/VS Code). Coverage is
  credited `enforced` for copilot/vscode only when the file is verifiably installed. Guards
  are bash-oriented, so on Windows PowerShell they catch bash-syntax commands but not
  PowerShell-native destructive syntax until a PowerShell guard ships (documented caveat).

## 0.2.0 — First release with an external contribution

MINOR: new features and adapters; compiled output for existing policies is unchanged
(golden-suite verified), but new surfaces exist.

- **Antigravity CLI adapter** — contributed by @alexsmolya, the project's first external
  contribution: `.agents/rules/chock.md` workspace rule, ambient/git-hook/CI surfaces
  (deliberately not pre-tool-use: no installer exists, so no claim is made).
- **Claude-format plugin emitter**: `chock plugin build --format claude|all --out-dir`
  renders each policy into Claude Code's plugin layout (read natively by Claude Code,
  Copilot CLI, VS Code and Grok Build), with the fail posture stated verbatim in every
  emitted description and per-format subtrees so no package has to lie for another
  client. Stale-output reconciliation, duplicate-id refusal.
- **`chock marketplace build`**: derives the marketplace index, a content-addressed
  `chock-market.lock` (sha256 per published plugin directory), and a generated
  `PLUGINS.md` catalog page from the built packages — never hand-listed, drift-checked.
- **Hook interpreter honesty**: the emitted hook command stays a single `python3`
  invocation -- a review of the proposed `python3 || python` fallback proved a chain
  can erase a deny verdict (a deny exit followed by a missing-interpreter exit reads
  as an error, and the first leg consumes stdin), so it was rejected with
  measurements. Instead every emitted description now states the per-client fail
  posture: fail-open clients allow silently without `python3` and a usable bash;
  fail-closed clients (VS Code) refuse matched commands; Windows needs the
  Microsoft Store `python3` alias disabled or Python installed.
- **Supply chain**: the Marketplace action no longer interpolates workflow inputs
  into shell (two HIGH template-injection alerts, fixed by env indirection); GitHub
  Releases are created by the runner's own `gh` CLI instead of a third-party action;
  the semgrep scanner installs hash-pinned via compiled requirements; Dependabot
  gets a 7-day cooldown.
- **CI pressure testing**: zizmor, actionlint, ShellCheck, and Semgrep (with custom
  rules encoding this project's own incidents) run as required checks; all three
  public repos are at zero open code-scanning alerts.
- **Fix**: `chock remove` refuses when a policy's manifest cannot be read — an
  unreadable manifest previously read as "not mandatory" and allowed deletion.
- **Fix**: `frontier_ingest` no longer prints and exits at import time; frontier
  validation shares one `STANDARDS_DIR` with ingestion.
- **Tests**: 755 (from 736); statement coverage 83%; new suites for the plugin
  emitter, marketplace, `chock remove`, and the frontier validation modes.


## 0.1.1 — Hardening and governance PATCH

Compiled output is byte-identical to 0.1.0 (golden-suite enforced); everything here is
validation, supply chain, documentation, and tests.

- **Fix**: policy-id validation now uses `fullmatch` — an id with a trailing newline
  was accepted by Python's `$`-before-newline matching. Found by the new
  property-based suite.
- **Supply chain**: every GitHub Action pinned to a commit SHA; least-privilege
  `permissions:` on all workflows; pip installs hash-pinned via compiled requirements;
  release artifacts now carry build provenance attestations; weekly coverage-guided
  fuzzing (atheris) of the id and selection parsers.
- **Governance docs**: GOVERNANCE.md (decision-making, roles, access continuity) and a
  public roadmap index; SECURITY.md gains advisory URL and response timelines.
- **Tests**: property-based suite for id validation and agent selection; unit suites
  for the lifecycle umbrellas and frontier ingestion (statement coverage 78% → 81%).
- **Marketplace**: the GitHub Action is listed as "Chock Governance Check" with branding.

## 0.1.0 — First public release

Everything below is the launch surface; `0.0.1a0` was a name-claiming pre-release, so this
is the first version with real contents.

- **Policies as code**: versioned policy manifests committed to the repo, compiled by
  `chock sync` to every enforcement surface each agent supports.
- **Enforcement surfaces**: pre-tool-use guards (Claude Code and Cursor), git hooks,
  a CI gate (`chock sync --ci` + commit-range mode), and ambient rules for
  instruction-file agents.
- **Coverage honesty**: per-agent, per-policy claims at three levels — `enforced`,
  `enforced-at-commit`, `advisory` — raised only when the installed mechanism is
  witnessed for that agent.
- **Arm-on-clone**: cloned repos re-arm through an ambient rule plus a consented
  SessionStart hook; git never clones hooks and Chock does not fight that boundary.
- **Catalog adoption**: `chock add <id>` installs hash-pinned policies from any
  catalog, public or private; every published policy ships with replayed evals.
- **Compliance frameworks built in**: OWASP Agentic Security Top-10, MITRE ATLAS,
  NIST AI RMF, EU AI Act — manifests claim framework coverage, `chock check` reports it.
- **Versioning contract**: PATCH releases never change compiled output (enforced by a
  golden-file suite); MINOR releases may.

## 0.0.1a0 — Name-claiming pre-release

Not a feature release. PyPI has no name-reservation mechanism — a project name is claimed only
by uploading a distribution — so this exists to claim `chock`, and to exercise the
release pipeline once on a disposable version before it matters.

Published as a pre-release rather than as `0.0.1` because PyPI versions are immutable: a
`0.0.1` uploaded now could never be replaced by the real one.

Contents are `0.0.1` as described below, plus Agent Plugins packaging. Treat it as early
access — the CLI surface, the manifest schema and the compiled output may all change before
`0.0.1`.

## 0.0.1 — Initial public baseline

First published baseline of the agent-neutral policy-engineering framework:

- Neutral policy spec with traced invariants (`spec/enforcement-matrix.md`), JSON schemas, and methodology.
- Meta-skills: `policy-init`, `validate`, `eval`, `optimize`, `chock-init` — all at lifecycle `review`, trust tier `community`.
- Deterministic tooling: validator, registry with script-integrity hashes, and dispatcher-based git hooks.
- Security posture: ambient-context integrity (SEC-1..7), deterministic-first execution (DET-1..4), effects/approval gating (EFF-1).
- Thin adapters for 13 agent surfaces with `AGENTS.md` as the single source of truth.
- The reference repo validates at 0 errors, 0 warnings, 0 infos under its own tooling.

Packaging and layout:

- Tooling ships as an installable `chock` package (`src/chock/`) with one
  CLI and activity-named subpackages: `validation/`, `registry/`, `hooks/`, `authoring/`.
- CLI subcommands: `validate`, `registry`, `install-hooks`, `check-matrix`.
- Taxonomy is agent-only: deliverables are skill, rule, hook, command, and subagent; no worker or headless orchestrator runtime.
- Every file in the repo respects the 300-line review budget, enforced by `tests/test_repo_standards.py`.
- Single owner handle `open-coder-ai` across provenance, reviews, and CODEOWNERS.

Pre-release iteration history (internal versions 0.2.x–0.6.x) is preserved in git log.
