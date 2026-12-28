# AGENTS.md

Guidance for AI agents working in this repo (any agent; Claude Code reads it through CLAUDE.md).

## What bindle is

A CLI that carries one person's Claude Code setup between machines while keeping each domain's context in its own place. A **bindle** is one domain's layer (personal, an employer, a client): a git repo shaped as a Claude Code plugin, with `memory/`, `notes/`, `rules.md`, skills and hooks. A folder turns bindles on in its `.claude/settings.local.json`; every attached bindle is on there and **at most one is writable** (new memories go to it). Read `docs/design.md` for the design and why; update it when a decision changes. Open work and next steps are [GitHub issues](https://github.com/ghaldring9294/bindle/issues): close or update the one a change resolves.

## Layout

- `bin/bindle`: the CLI entry point (`bin/py` finds a working Python for hooks and the MCP server; `bin/py.cmd` is its Windows twin, so `.mcp.json` runs without `bash` on PATH); the CLI is the `bindle/` package (`core.py` shared helpers, `folders.py` for what a folder has attached and the one `attach` and one `detach` that change it, `commands.py`, `upgrade.py`, `promote.py`, `global_rules.py` for `bindle global`, `machine.py` for `bindle machine`, `cli.py`). Python standard library only; must run on 3.9.
- `bindle/folders.py`: the only code that reads or changes a bindle's traces in a folder's `.claude/settings.local.json` (marketplace and plugin, lock rules, `autoMemoryDirectory`). `attach`, `detach` and `doctor` all go through it (`memory_target`, `find_attachment`, `check_attach`, `attach`, `detach`), so fix a case there, once, and never read or write those settings from a command.
- `bin/bindle-hook`: what a bindle's hooks run: a thin entry point for `bindle/hook.py`. Each bindle's copy of `templates/bindle/hooks/run` finds it through `~/bindles/bindle.path`, which bindle writes (`write_bindle_path` in `bindle/core.py`).
- `bin/bindle-server`: the MCP server; exposes bindle operations as tools over JSON-RPC 2.0 / stdio. The plugin's `.mcp.json` starts it; Claude Code calls the tools directly instead of running CLI commands.
- `templates/bindle/`: what `bindle new` copies. Files listed in `MANAGED` (in `bindle/core.py`) are copied byte for byte into every bindle and `bindle doctor` flags drift, so change them only here, deliberately, then update existing bindles. `templates/bindle/hooks/run` must stay free of logic, so bindles rarely need upgrading: it only finds bindle and hands over.
- `bindle/hook.py`: the one implementation of the hooks, sync, the writable check, the secret check and reading the `bindle global` block. Every bindle's hooks run it and the CLI imports it (`core.hooks()`), so never reimplement that logic in the CLI. It is not copied into bindles.
- `tests/`: `python3 -m unittest discover -s tests` (fast, fake `claude`): one test file per area (folders, doctor, install, docs, upgrade, promotion, sync, global, regressions), with the fixture they share in `tests/support.py`; `tests/e2e.sh` (real Claude Code in a scratch folder; costs a few short sessions).
- `.claude-plugin/`: the plugin manifest (`plugin.json`, `marketplace.json`); bindle itself is a Claude Code plugin, installable with `/plugin marketplace add`.
- `.mcp.json`: declares the MCP server the plugin provides; Claude Code starts `bin/bindle-server` when the plugin loads. Opened in a clone of this repo, Claude Code also offers it as a project server: decline that (or list `bindle` in `disabledMcpjsonServers`), since `${CLAUDE_PLUGIN_ROOT}` is empty outside a plugin, so it fails to start, and the installed plugin already provides it.
- `commands/bindle.md`: the `/bindle` command, provided by the plugin. It's how Claude in **any** session understands bindle and handles requests like "attach craft here", so it must describe every tool and when to use it.
- `commands/docs.md`: the `/bindle:docs` command; prints links to the README, reference, design doc, migration guide and changelog.
- `skills/promote/`: the promotion skill (`/bindle:promote`), provided by the plugin. Drafting is judgment; the `promote` tool (or `outbox_add` then `collect`, for a target on another machine) does every write and check.
- `skills/memory-audit/`: the memory audit skill (`/bindle:memory-audit`), which `bindle doctor`'s size warnings point to. `skills/memory-audit/audit.py` measures a bindle's memories (standard library only, any OS); Claude judges each one and the person approves every change.
- `skills/onboard/`: the onboarding skill (`/bindle:onboard`), offered by the session check when no bindles exist. Walks through creating or cloning a first bindle, making it global, and seeing it work.
- `hooks/hooks.json`: the plugin's session-check hook (warns when a session starts inside a domain folder without its bindle, when bindle or a bindle needs updating, and when no bindles exist yet).
- `docs/reference.md`: the full reference (everyday use, CLI commands, configuration, safety, troubleshooting).
- `MIGRATION.md`: instructions an agent follows to move an existing setup into bindles.
- `CHANGELOG.md`: a change adds its entry under `## Unreleased` at the top and doesn't pick a version number (two changes written at once would both claim the next one); say "run `bindle upgrade`" when managed files or the layout change.
- `tools/release.py`: makes a release. `python3 tools/release.py patch|minor|major` names the Unreleased section with the next version and sets it in `.claude-plugin/plugin.json`, the one place the version is kept (`VERSION` in `bindle/core.py` reads it). Commit that, merge it by PR, then tag the merge commit on main `vX.Y.Z` and push the tag. Machines get merged changes at the next release: the plugin updates when its version changes, and `bindle update` moves a clone to the newest tag, not to the tip of main.

## Rules

1. **Never add, change or push a remote** for a bindle. Where a bindle lives is the person's call.
2. **Never write into a bindle that's read-only in the current folder.** Material moves between bindles only through promotion (an outbox the person reviews), never a direct edit.
3. **Keep this repo employer-free:** no employer names, systems or data, in code, docs or examples (use Acme, Globex).
4. **Use Claude Code's native mechanisms** (plugins, `autoMemoryDirectory`, hooks) rather than custom loading.
5. **Tests encode why:** each test says what breaks for a person if it fails. Before committing, run the tests for what changed (`python3 -m unittest tests.test_sync`, or `python3 -m unittest discover -s tests -k <name>`), plus the docs and version checks (`python3 -m unittest tests.test_docs`); CI runs the full suite on macOS, Linux and Windows, and a PR merges only when it passes.
6. **Docs ship with the change, in the same commit.** A change to a command, a behaviour or a decision updates every place that describes it:
   - `README.md` (front page), `docs/reference.md` (full reference) and `commands/bindle.md` (Claude operating bindle): tests check that the reference and the command both name every command and option, and that every `bindle …` line in a code block in the README, reference and MIGRATION.md parses
   - `skills/promote/SKILL.md` and `MIGRATION.md`, when promotion or setup changes
   - `docs/design.md`, when a decision or its reason changes
   - `templates/bindle/AGENTS.md`, when the bindle layout changes
   - this file's Layout, when a module or script is added, renamed or removed (a test checks it names every one, and only paths that exist)
   - `CHANGELOG.md`, under `## Unreleased` (a test checks the newest numbered entry is `VERSION`)

   Before committing, check that nothing in these contradicts the change (grep for the command or term). Docs are written for a general audience.
