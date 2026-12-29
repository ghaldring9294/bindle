# Reference

Full documentation for bindle. See the [README](../README.md) for what bindle is and how to start.

Contents: [Installing](#installing) · [Everyday use](#everyday-use) · [Using the terminal](#using-the-terminal) · [Configuration](#configuration) · [Safety](#safety-and-boundaries) · [Updating](#updating) · [Renaming](#renaming-a-bindle) · [Troubleshooting](#troubleshooting) · [Limits](#limits) · [Scenarios](#scenarios)

## Installing

You need Claude Code 2.1.74 or later, git, and Python 3.9 or later. It runs on macOS, Linux and Windows. On Windows, install [Git for Windows](https://git-scm.com/download/win) (Claude Code runs hooks in its Git Bash) and Python from [python.org](https://www.python.org/downloads/).

In Claude Code, run:

```
/plugin marketplace add https://github.com/ghaldring9294/bindle.git
/plugin install bindle@bindle --scope user
```
If the remote URL doesn't work, clone the repo first and add it by local path:
```
git clone https://github.com/ghaldring9294/bindle.git
/plugin marketplace add /path/to/bindle
/plugin install bindle@bindle --scope user
```
Adding the marketplace only makes the plugin available; the install turns it on, and user scope turns it on in every folder (your bindles still load only where you attach them). This gives you the `/bindle` command, the `/bindle:promote` and `/bindle:onboard` skills, MCP tools that Claude calls directly (attach, detach, doctor, sync and so on — no shell commands needed), and the session-check hook that warns when a session starts inside a domain folder without its bindle, and when bindle or a bindle needs updating.

The session check warns inside folders you've attached a bindle to as writable; everywhere else it stays silent. In any folder, it also says when bindle has a new release (it checks for new tags in the background, at most once a day; set `BINDLE_UPDATE_CHECK=off` to stop that. Installed as a plugin, bindle has no git folder of its own, so it asks its remote for the list of releases and keeps it in `~/bindles/release-tags`) or when a bindle needs `bindle upgrade`.

## Everyday use

**Terms:**

| Term | Meaning |
|---|---|
| **Bindle** | A git repo for one domain: its skills, commands, hooks, memory, notes and rules. Technically, a Claude Code plugin with a few extra folders. |
| **Domain** | A boundary you want to keep: an employer, one client, your side projects. One bindle per domain. |
| **Global bindle** | A bindle turned on in every session and folder (`bindle global`): your professional toolkit, general rules and skills with nothing from any one domain, that can largely replace `~/.claude/CLAUDE.md`. Name it what you like (these docs call it craft). |
| **Explicit writes** | A bindle that takes material only through promotion, never automatic memories. Suits a global bindle: it stays general and lean. A domain bindle takes implicit writes, so it can be writable. |
| **Attach** | Turn a bindle on for a folder. Every session started from that folder loads it. |
| **Writable** | The one attached bindle that new memories are saved to. A folder has at most one. |
| **Read-only** | Any other attached bindle. Its skills, rules and memories load, but sessions can't edit it. |
| **Promotion** | The only way material moves between bindles: a general rewrite you approve, checked for domain names and secrets on the way out. |

**What loads when you start Claude Code in a folder:**

| From each attached bindle | Writable bindle | Read-only bindle |
|---|---|---|
| Skills, commands, agents, hooks (named `<bindle>:<name>`) | yes | yes |
| `rules.md` (standing instructions) | yes | yes |
| `memory/MEMORY.md` (the memory index) | yes, by Claude Code | yes, shown by the bindle's hook |
| Where its notes are, and uncommitted work to commit | yes | no |

Bindles not attached to the folder contribute nothing. Individual memory files load on demand when the index points to something relevant.

**Two kinds of bindle, by design.** A **domain** bindle (`implicit` writes) can be writable: memories save there automatically during a session. A **global** bindle (made global with `bindle global`, usually with `explicit` writes) takes material only through promotion, so nothing lands in it by accident. It loads in every session on every machine, so everything in it should be general and worth carrying everywhere; keep it lean, and put domain-specific detail in the domain's bindle. The name is yours to pick; these docs call it craft. When you say "add this to my craft", Claude reaches for promotion: a general draft, checked against the source bindle's private terms and for secrets, saved only once you approve.

**Memory.** Claude saves new memories into the writable bindle's `memory/` and organizes them as it judges best. The suggested default: a memory about only one project goes in `projects/<project>/` with that folder's own `index.md`, and `MEMORY.md` keeps one pointer line per project, so the index loaded at every start stays short. To keep memories lean, ask Claude to "audit my memories" (`/bindle:memory-audit`): a script measures them (size, links, index entries, what loads every session), Claude proposes keep, trim, merge or prune for each one in a worksheet in the bindle's `notes/`, and nothing changes until you approve. A bindle that's read-only there changes only through promotion.

**Sync.** With `"sync": true` in `bindle.json`, each session start pulls the latest from the bindle's remote, and each session end commits changes under `memory/`, `projects/`, `outbox/` and `notes/` (except `notes/scratch/`) and pushes them. A bindle that's read-only in the folder is only pulled, never pushed, except one that takes explicit writes (typically a global bindle): sync pushes commits already made in it (a promotion) but never commits there, and says in the terminal when it has uncommitted edits, so you commit them on purpose. A promotion pushes the bindle it lands in straight away, from whichever folder it's made, and says so; if the push fails, the commit stays local and it says how to push it. Without a remote, it commits locally. Everything else (skills, rules) you commit yourself; the session start reminds you when something's waiting. `bindle sync` does the same on demand.

**Notes.** Each bindle has a `notes/` folder for anything you want to keep, such as plans and research. Notes aren't loaded automatically; the session is told where they are. `notes/scratch/` is ignored by git, for things that should never leave the machine.

**Rules.** A bindle's `rules.md` is shown at every session start where it's attached, as standing instructions. Keep it short (it must stay under 9,000 characters) and put detail in memory or notes.

**A bindle everywhere (`bindle global`).** Rules shown by a hook reach the main session only, not subagents, and a bindle's agents and skills load only in folders where it's attached. For a bindle you want in every session, every subagent and every folder (how you work, and the agents and skills you build up; these docs call that bindle craft), make it global:
```
bindle global craft        # craft's rules, memory index, agents, skills and hooks are on everywhere, from the next session
bindle global craft --off  # back to loading only where it's attached
```
This adds imports of the bindle's `rules.md` and its memory index (`memory/MEMORY.md`) to a marked block in your user `CLAUDE.md` (`~/.claude/CLAUDE.md`, or in `$CLAUDE_CONFIG_DIR` when that's set), which Claude Code reads in every session and passes to subagents. Everything else in that file stays exactly as it was, including its line endings; running it twice changes nothing. So a global bindle works as a portable `CLAUDE.md`: its rules always load, and its memories load when their index line is relevant. Global also installs the bindle's plugin at user scope, so its agents, skills and commands are on in every folder (as `<bindle>:<name>`), and its hooks run in every session; where it's also attached, Claude Code loads it once. A bindle that takes explicit writes is locked against Claude's edit tools everywhere, as it is where it's attached; promotion still changes it, since bindle writes those changes itself. A bindle made global before 0.37.0 has only the imports: run `bindle global <name>` again (`doctor` says when). Where a global bindle is also attached, its hook stops showing `rules.md` and the index, so they don't load twice. Changes apply from the next session. With its plugin on everywhere, a global bindle's own hook keeps it current in every session; for one without the plugin, the session check pulls it at every session start when sync is on (never a commit; for one that takes explicit writes, it pushes commits already made and names uncommitted edits), and says in the terminal when one is behind its remote or the pull fails. `doctor` flags an import whose bindle moved or was renamed, a global `rules.md` and index together over 12,000 characters (every session and subagent pays for them; it suggests `/bindle:memory-audit`), and a block written by an older bindle (run `bindle global <name>` again). If you set `CLAUDE_CONFIG_DIR` in a settings file's `env` rather than your shell, set it in your shell too, so bindle finds the same file.

**Which machine (`bindle machine`).** Memories reach every machine, but some facts hold on only one ("this laptop is slow; use pre-built tools"). Name each machine once, and every session and subagent knows where it runs:
```
bindle machine work-mac    # writes "This machine: work-mac (MacBookPro18,3, arm64, macOS 26.3)" into the block
bindle machine             # shows the name and what's detected
```
The name stays on this machine (in `~/bindles/registry.json`); model, architecture and OS are detected, and the session check updates the line when they change. Onboarding asks for a name, and the session check asks once if none is set. Claude then saves what's true everywhere as is, and names the machine in a memory that holds on only one.

## Using the terminal

Everything above works through Claude. To run bindle yourself, or script it, the same operations are a `bindle` command.

### Install the command

```
git clone https://github.com/ghaldring9294/bindle.git
bindle/bin/bindle install
```
`install` puts the `bindle` command in `~/.local/bin`. If `~/.local/bin` isn't on your `PATH`, it tells you how to add it.

**On Windows,** run `python bindle\bin\bindle install` after cloning. Without developer mode, Windows doesn't allow symlinks, so `install` copies files instead and writes a `bindle.cmd` launcher; run `bindle install` again after updating bindle. Add `%USERPROFILE%\.local\bin` to your `PATH`.

### Quick start

Create a craft bindle for your general rules and skills, and a domain bindle for one folder of work (here `~/acme`), then turn both on there. Commands find a bindle in `~/bindles/` by its folder name, and one elsewhere (like a domain bindle in its folder) by the name it was created or attached with (set `BINDLE_HOME` to use another home folder). Run `bindle` alone to see every command.

1. **Create the bindles.** Each is a local git repo; bindle never sets a remote.
   ```
   bindle new craft --at ~/bindles/craft --sync
   bindle new acme --at ~/acme/.bindle --sync
   ```
2. **Give each a private remote** so it can travel between machines (any git host):
   ```
   cd ~/bindles/craft
   git remote add origin git@github.com:you/bindle-craft.git
   git push -u origin HEAD
   ```
   and the same in `~/acme/.bindle`.
3. **Turn them on.** Make craft's rules load everywhere, and attach both to the folder you launch Claude Code from, with acme as the writable bindle:
   ```
   bindle global craft
   bindle attach acme ~/acme --writable
   bindle attach craft ~/acme
   ```
   `craft` is short for `~/bindles/craft`; a path works too.
4. **Check it:**
   ```
   bindle doctor ~/acme
   ```
   You should see `acme: on, writable, sync on`, `craft: on, read-only, sync on` and `No problems found.`
   If you installed from a git clone rather than the plugin, turn on the session check (`bindle install --session-check`).
5. **Start Claude Code from `~/acme`.** The first lines of the session name the bindles and say which is writable. Ask Claude to remember something; it lands in `~/acme/.bindle/memory/`, and with sync on, it's committed and pushed when the session ends.

On another machine: install the plugin (`/plugin marketplace add <bindle-repo-url>`), clone each bindle to the same kind of place (`git clone <url> ~/bindles/craft`; plain `git clone <url>` would put it in the current folder as `bindle-craft`), and `bindle attach` once per folder.

### Commands

| Command | What it does |
|---|---|
| `bindle install [--cleanup] [--session-check \| --no-session-check]` | Put `bindle` on your `PATH` for terminal use (optional when installed as a plugin); `--cleanup` removes old-style command/skill links and user-level hook left by an earlier install; `--session-check` and `--no-session-check` add or remove a legacy user-level hook (the plugin provides this now) |
| `bindle session-check [<folder>]` | Show what the session check would say for a session started in that folder (the installed hook runs it with `--hook`) |
| `bindle new <name> [--at <dir>] [--sync] [--audience …] [--writes …]` | Create a bindle repo (default location `./.bindle`) |
| `bindle attach <bindle> [<folder>] [--writable] [--repos] [--dry-run]` | Turn a bindle on for a folder, and say what loads there (rules and memory index size, skills, agents and commands by name, code such as MCP servers by name); `--writable` makes it the one new memories go to; `--repos` also does each git repo directly inside the folder (not a bindle that sits there, which it names and leaves alone); `--dry-run` shows what would load and changes nothing |
| `bindle detach <name-or-path> [<folder>] [--repos]` | Turn a bindle off for a folder and clear what it set there: its plugin, its lock and, for the writable one, the memory folder. Give the old path (or the old name) for a bindle whose folder is gone or that was renamed in place, and the exact path of a memory folder left set with nothing else; `--repos` also each git repo directly inside it that has it |
| `bindle terms <bindle> [<folder>]` | Suggest private terms from the domain folder's repos, for you to pick from |
| `bindle leaks` | Look for each bindle's private terms in every other bindle on this machine; prints where (bindle, file, line, term), never the text |
| `bindle machine [<name>]` | Show or set this machine's name; bindle writes it with the detected model, architecture and OS into its block in your user `CLAUDE.md` |
| `bindle global <bindle> [--off] [--dry-run]` | Turn a whole bindle on in every session and subagent, in every folder: its `rules.md` and memory index (imports in your user `CLAUDE.md`) and its plugin at user scope, and say what that brings, as `attach` does; `--dry-run` shows it and changes nothing; `--off` removes both, by name or by the path `doctor` shows for one that moved |
| `bindle list [<folder>]` | List your bindles: those in `~/bindles`, those in its registry and those on in the folder, with whether each is writable, read-only or not attached there |
| `bindle doctor [<folder>]` | Show what's on, what's writable, unsaved work, warnings and problems, with the command that fixes each problem |
| `bindle sync [<folder> \| --all]` | Commit and push the writable bindle's memories and notes, then pull the bindles that are on. `--all`: every bindle `bindle list` finds |
| `bindle update [--push \| --no-push]` | Pull bindle itself, refresh its install and its plugin, then pull every bindle and upgrade each one that's current, and bring each global bindle's plugin and the machine line up to date. It pushes the upgrade for each bindle with sync on, the way sync pushes (fetch first, the secret check), and names the push command for one with sync off; `--push` pushes those too, `--no-push` pushes none. It commits nothing but the upgrade: unsaved memories and notes are never committed by it |
| `bindle upgrade [<bindle> \| --all] [--dry-run]` | Bring a bindle's managed files up to this version of bindle |
| `bindle promote <source> <draft> --into <target> --name <slug> [--kind …] [--description …] [--allow <term>] [--replace] [--remove] [--dry-run]` | Copy an approved, general draft into another bindle on this machine, after the private-terms and secrets checks, commit it there and, when the target has sync on, push it. `--kind file` places any other file by its path (`--name rules.md`, `--name .gitignore`; `.claude/`, `.claude-plugin/` and `.mcp.json` need `--allow <path>`); `--replace` updates what's there (with `--description`, a memory's index line too); `--remove` (no draft) takes the item out; `--dry-run` shows the diff. Source and target can be the same bindle, to change one that's read-only here (secret check only) |
| `bindle outbox add <bindle> <draft> --name <slug> [--kind …] [--description …] [--allow <term>]` | Store an approved draft for promotion, after the leak and secret checks |
| `bindle outbox list <bindle> \| --all` | Show a bindle's outbox, or every outbox that has items |
| `bindle outbox clean <bindle> [--items …] [--dry-run]` | Remove items already collected (they're in the target and in git history) |
| `bindle outbox remove <bindle> --items … [--dry-run]` | Drop named items, collected or not (an approval you changed your mind about) |
| `bindle collect <source> --into <target> --items <slugs> [--allow <term>] [--dry-run]` | Move approved outbox items into another bindle, showing each one's content (`--dry-run`: show it, move nothing); a private term allowed at approval needs `--allow` again |

`<bindle>`, `<source>` and `<target>` take a bindle's name (a folder in `~/bindles`, or a bindle in its registry) or its path. `<folder>` always means the folder you start Claude Code from; it defaults to the current one. Run `bindle <command> --help` for every option.

## Configuration

bindle uses Claude Code's own mechanisms rather than replacing them: plugins for skills and hooks, the `autoMemoryDirectory` setting for memory, and permission rules for the read-only lock. The `bindle` command writes a folder's `.claude/settings.local.json` and reads it back; the only things it keeps are `~/bindles/registry.json`, a plain list of where your bindles live, so you can name them from any folder, and `~/bindles/bindle.path`, one line saying where bindle itself is installed.

**A bindle's layout:**

```
bindle.json            name, layout version, sync, audience, writes
.claude-plugin/        the plugin manifest (its name is the prefix: acme:<skill>)
skills/ commands/ agents/
hooks/                 managed by bindle; don't edit (doctor flags changes). They start bindle's own hook code
memory/                MEMORY.md plus one file per memory
projects/<project>/    memories and notes about one project
notes/                 your notes; notes/scratch/ is never committed
rules.md               standing instructions for this domain
private-terms.txt      names that must never leave this bindle
outbox/                approved items waiting for a target on another machine
AGENTS.md              orientation for AI agents working in the bindle
CLAUDE.md              imports AGENTS.md, so Claude Code reads it too
README.md              what the bindle is, for anyone opening its repo
.gitignore .gitattributes   what stays on this machine; line endings and index merges
```

**`bindle.json`:**

| Field | Values | Effect |
|---|---|---|
| `name` | lowercase letters, digits, hyphens | The bindle's name, and the prefix of its skills. Pick it for how you'll type it. |
| `sync` | `true` / `false` | Pull at session start; commit and push `memory/`, `projects/`, `outbox/` and `notes/` at session end |
| `audience` | `private` / `shared` / `public` | Who the bindle is for. Visibility itself is your git host's setting. |
| `writes` | `implicit` / `explicit` | `explicit` bindles take material only through promotion and can't be writable |
| `bindle_version` | set by `new` and `upgrade` | The bindle version that last wrote its managed files. An older copy of bindle refuses to upgrade it and asks you to pull bindle instead. |

**`~/bindles/registry.json`:** where bindles outside `~/bindles` live, by name (`{"bindles": {"acme": "/Users/you/acme/.bindle"}}`). `new` and `attach` keep it current; you can edit it. It also records, under `domains`, each folder a bindle was attached to as writable, which is where the session check looks; `detach` removes the entry. Names must be unique on a machine, because Claude Code's marketplace names are machine-wide; `new` and `attach` warn about a duplicate.

**`~/bindles/bindle.path`:** one line naming the folder bindle is installed in on this machine. Each bindle's `hooks/run` reads it to find bindle's hook code, so the code is in one place and a bindle rarely needs upgrading. bindle writes it for you: the session check keeps it current, and any bindle command rewrites it when it's missing or names a folder that's gone. If a session start says a bindle's hooks didn't run because bindle wasn't found, install or update bindle's plugin and start a new session.

**`private-terms.txt`:** one name per line (organization, products, repos, ticket prefixes, people). Matching ignores case and whole words only; a term ending in punctuation, like the ticket prefix `ACME-`, also matches what follows it. Anything promoted out of the bindle is checked against these. `bindle terms <bindle>` suggests candidates from the domain folder: its name, its repos' names and remotes, and ticket prefixes in their commits. You choose which to add; it never writes the file. `doctor` warns when the writable bindle has none.

**What `attach` writes** into the folder's `.claude/settings.local.json` (shown for a writable bindle; nothing is copied or linked):

```json
{
  "extraKnownMarketplaces": {
    "bindle-acme": { "source": { "source": "directory", "path": "/Users/you/acme/.bindle" } }
  },
  "enabledPlugins": { "acme@bindle-acme": true },
  "autoMemoryDirectory": "/Users/you/acme/.bindle/memory"
}
```

A read-only bindle gets a permission rule instead of `autoMemoryDirectory`: `"permissions": { "deny": ["Edit(//Users/you/bindles/craft/**)"] }`.

**MCP servers.** To have the same tools on every machine where a domain is attached, put its MCP servers in the bindle's `.mcp.json`. Claude Code starts them in every session where the bindle is on, and their tools are named `mcp__plugin_<bindle>_<server>__<tool>`. Keep secrets out of the file: refer to environment variables, which each machine sets (from a password manager or your shell profile), and use `${CLAUDE_PLUGIN_ROOT}` for files inside the bindle.

```json
{
  "mcpServers": {
    "tracker": {
      "command": "npx",
      "args": ["-y", "some-tracker-mcp"],
      "env": { "TRACKER_TOKEN": "${ACME_TRACKER_TOKEN}" }
    },
    "helper": {
      "command": "python3",
      "args": ["${CLAUDE_PLUGIN_ROOT}/servers/helper.py"]
    }
  }
}
```

Claude Code runs a server's `command` directly, not through bindle's hook launcher, so the command has to exist under that name on every machine. On Windows, `python3` usually opens the Microsoft Store instead of Python, so the `helper` example above would fail there. For a server that must run everywhere, prefer `npx` or `node`, or give each machine a command with the same name.

A server that only exists on one machine (a local path, a tool installed in one place) stays in that machine's own setup (`claude mcp add --scope user`), with a line in the bindle's `notes/` saying how to add it. Connectors that come with your Claude account follow your login and need no setup. A read-only bindle's servers run code on your machine, so `doctor` lists them under Warnings.

**What's in git, and what isn't:**

| In git (carried to every machine) | Not in git (stays on the machine) |
|---|---|
| Each bindle's memories (committed at session end with sync on) | Uncommitted edits in a bindle (`doctor` shows them) |
| A bindle's MCP server definitions (`.mcp.json`) | The secrets they read from environment variables |
| Everything else you commit in a bindle | `notes/scratch/` and anything else a bindle ignores |
| The bindle tool itself | Your Claude Code setup outside bindles: `~/.claude/CLAUDE.md`, `settings.json`, skills not in a bindle, MCP servers, session history |
| | A folder's attach settings (recreated with `bindle attach`) |

## Safety and boundaries

- **One writable bindle per folder.** Every new memory has exactly one destination, so a session can't save one client's context into craft or another client's bindle by mistake.
- **Read-only bindles are locked against Claude's file-editing tools.** `attach` adds a permission rule, so Claude can't edit them. It isn't a sandbox: it doesn't cover shell commands, though Claude Code refuses attempts to work around the lock that way.
- **Promotion is the only way bindle moves material between bindles.** Material crosses as a general rewrite you approved. `promote` (and `outbox add`) check it against the source's private terms (in its name, description, file names and contents) and for credentials, and Claude Code's permission prompt shows exactly what moves. An item that waits in an outbox gets a hash, and `collect` refuses it if it changed since you approved it. The private terms are a backstop for names you've listed, not a guarantee: the check matches names, so it can't catch a leak that's been paraphrased. Your approval is the real check.
- **Nothing checks what a session writes, but you can audit it.** A session in one domain with another's code open could save that domain's names into its own memories or notes. `bindle leaks` (ask Claude to "check my bindles for leaks") looks for each bindle's private terms in every other bindle's files and prints only where: bindle, file, line and term, never the text around it. A hit is a prompt to look: reword it, move it where it belongs, or leave it if it's a coincidence.
- **A read-only bindle is visible, not sealed.** Its rules and memory index are shown in sessions where it's attached, so what a session sees there could end up in the writable bindle's memories. Attach a bindle to a folder only if that domain may see it, which is why a client's bindle stays off in other clients' folders and craft holds only general material.
- **Secrets are never pushed by sync.** A memory, project, outbox or note file that looks like it holds a credential is held back (the rest still sync), the next session start says so, and `doctor` reports it. Sync also checks everything it's about to push that the remote doesn't already have, so a secret committed by hand stays local too, even if a later commit removed it; `doctor` says how to take it out of those commits. `doctor` also checks notes and suggests moving a secret to a password manager, leaving a pointer in the note.
- **A bindle inside a project repo is excluded there.** `bindle new` adds it to that repo's `.git/info/exclude`, so a `git add -A` in the project can't commit your bindle. `doctor` warns if a repo would commit or already tracks one.
- **bindle never adds or pushes a remote.** Where each bindle lives is your decision. A work bindle belongs only on storage your employer allows.
- **Trust what you attach.** A bindle's hooks and servers run with your permissions, and its skills and rules are instructions to Claude. Attach only bindles you control or trust. `attach` and `global` list what a bindle loads (`--dry-run` to see it first) and warn when a read-only bindle runs code beyond bindle's own hooks, naming its MCP servers; `doctor` warns too, and if a sync pulls changes to such code, the session start says so in the terminal before it next runs. These are warnings, not blocks: you decide.

## Updating

**The usual way: say yes.** When a session starts and a new release is out, or a bindle is due for an upgrade, the session check says so and Claude offers to update. One yes runs `bindle update`, and then you restart Claude Code.

**By hand,** however bindle was installed:
```
bindle update            # update bindle and its plugin; pull and upgrade every bindle; push the ones that sync
bindle update --push     # the same, pushing the bindles with sync off too
bindle update --no-push  # the same, leaving every upgraded bindle for you to push
```
An update is only the update: it commits the files bindle manages inside each bindle and nothing else, so memories and notes you haven't saved are never committed by it (`bindle sync` is what commits those). A bindle with sync off is one you push by hand, so update leaves its push to you unless you pass `--push`.

Installed as a plugin, a release that changes the files inside bindles takes two rounds: the first update upgrades the bindles with the version already running and then updates the plugin, so the next session offers the upgrade again.
`update` fast-forwards bindle's own clone to the newest release, the newest `vX.Y.Z` tag on its branch (it stops if you've changed files there). Changes merged since that release stay out until they're released, the same as for a plugin install; a clone you moved past the release yourself is left where it is. If bindle's history on GitHub was rewritten, it resets the clone to match, but only when every commit in the clone was already on the remote, so nothing of yours is lost; otherwise it stops and says so ([fix](../README.md#install)). Then, for every bindle in `~/bindles` and its registry, it pulls (fast-forward only) and upgrades it. So on each machine `bindle update` is the whole routine: no pulling each bindle by hand first. A bindle it can't bring up to date (offline, diverged from its remote, or an uncommitted change the pull would overwrite) is left exactly as it was and not upgraded, and update says why: upgrading a copy that's behind would make a commit that competes with the same upgrade pushed from another machine. Commit or stash, then run it again. Uncommitted changes the pull doesn't touch are kept. It pushes each bindle it upgraded that has a remote and has sync on, along with any commits there that hadn't been pushed yet, and exits with an error if a push fails; for the others, and for all of them with `--no-push`, it lists the push commands instead. Finally it takes care of the parts that live in Claude Code rather than git: it updates bindle's plugin, installs each global bindle's plugin at user scope if a newer `bindle global` would have, and refreshes the machine line (and says so if the machine has no name yet: `bindle machine <name>`). Restart Claude Code afterwards.

The session check tells you when an update is available, and Claude offers to run it. `doctor` prints a ready-to-run `bindle upgrade` for each bindle that's behind. A bindle that's read-only in the folder is locked to Claude, so run that upgrade yourself (in Claude Code, prefix it with `!`). [CHANGELOG.md](../CHANGELOG.md) lists what changed in each version, and says when an upgrade is needed. Most releases need none: the code a bindle's hooks run lives in bindle, so updating bindle's plugin is enough, and `bindle upgrade` matters only when the few files bindle keeps inside each bindle change.

## Renaming a bindle

A bindle's name appears in three files, and Claude Code knows it by those names in every folder it's attached to, so rename in this order:

1. `bindle detach <old name> <folder>` in every folder it's attached to.
2. Change the name in all three files: `bindle.json` (`"name"`), `.claude-plugin/plugin.json` (`"name"`) and `.claude-plugin/marketplace.json` (`"name": "bindle-<new>"`, and the plugin entry's `"name"`). Commit.
3. Optionally rename its folder (and its GitHub repo).
4. `bindle attach` it again in each folder, then `bindle doctor`, which flags names that still disagree.

Its skills are then `/<new name>:<skill>`; update anything that refers to the old names.

## Troubleshooting

Start with `bindle doctor <folder>`; it explains most problems and prints the fix.

| Symptom | Cause and fix |
|---|---|
| `doctor` says nothing is at a bindle's path | The bindle moved. Attach it again from its new path. |
| `doctor` says memories are set to go to a folder that doesn't exist | The writable bindle was deleted or moved. Attach a bindle with `--writable`, which replaces the setting, or run the `bindle detach <path>` it prints to go back to Claude Code's default folder. |
| `doctor` says memories are set to go to a path from another operating system | The folder is shared with, or was copied from, a machine on another system (a Windows path seen from WSL, macOS or Linux). bindle can't tell from here whether that path is still in use, so attach won't replace it. If the folder is still used from there, leave it; otherwise run the `bindle detach <path>` it prints, then attach. |
| "already writes memories to …" | The folder has a writable bindle, or a memory folder you set yourself. The message gives the `bindle detach` that clears it; then attach again. |
| `doctor` says a global import isn't there | A global bindle moved or was renamed, so its rules load nowhere. Run the `bindle global --off <old path>` it prints, then `bindle global <name>`. |
| A skill shows up twice | An old copy is still in `~/.claude/skills/`. Remove it; the bindle provides it now. |
| Memories didn't reach the other machine | Closing the app or killing the terminal can skip the end-of-session sync; the next session start in that folder commits and pushes them. `bindle sync` does it now. `doctor` shows the last sync result. |
| Sync says "push failed" | Usually credentials. With two GitHub accounts on one machine (say work and personal), the credential manager may offer the wrong one. Put the account in the remote URL so git asks for it once and remembers it per repo: `git -C <bindle> remote set-url origin https://<user>@github.com/<user>/<repo>.git`, then `git -C <bindle> push` by hand. Over SSH, use a host alias per account. |
| Sync refused to commit | A memory looks like it holds a credential. `doctor` names the file; remove the secret. |
| "attach refuses a folder inside a git repo" | Claude Code reads settings at the repo root. Attach the repo root, or a folder that isn't inside a repo. |
| "read-only but not locked" | The bindle was attached before locks existed. Run the same `bindle attach` again. |
| Rules seem ignored | `doctor` warns when `rules.md` is over 9,000 characters; the hook can show only 10,000. In a subagent, only global rules load (`bindle global`). |

## Limits

- **Windows needs Git for Windows and Python.** Hooks run through Git Bash and find Python as `python3`, `python` or `py`. On Windows, Claude Code reads a folder's settings in that folder, so `attach` accepts a folder inside a repo there.
- **Claude Code shows only the first 200 lines or 25 KB of `MEMORY.md`.** Keep the index short; put project memories in `projects/`.
- **A read-only bindle's memory index is shown through a hook, capped at 10,000 characters.**
- **A repo's notes don't load automatically when you work inside that repo.** Launch from the folder that holds your repos, and the session is told where the notes are.
- **Attach settings are per machine.** Each machine runs `bindle attach` once per folder.

## Scenarios

Each uses made-up names; replace the paths with your own, and each gives what you'd ask Claude, then the commands it runs (see [Using the terminal](#using-the-terminal)).

**An employee.** Your employer's bindle lives in your work folder and is writable there; your global bindle (here, craft) is on read-only. In a session started from `~/acme`, ask:

> "Make a bindle for ~/acme, and attach craft here too."

Claude creates the bindle, suggests private terms (names that must never leave it) for you to pick from, and attaches both:
```
bindle new acme --at ~/acme/.bindle
bindle terms acme                    # names to keep inside it; add the ones that apply to private-terms.txt
bindle attach acme ~/acme --writable --repos
bindle attach craft ~/acme           # craft = ~/bindles/craft
```

**Launching from a repo inside the domain folder.** Claude Code treats each git repo as its own starting point: a session started in `~/acme/web` reads `~/acme/web/.claude/settings.local.json`, not `~/acme`'s, and keeps its own memory folder. Either start Claude from `~/acme` (it sees every repo, and the bindle is on), or also attach the bindle to each repo you start from for narrow work:

> "Attach acme to every repo in ~/acme too."

`--repos` does the folder and every git repo directly inside it in one go. Ask again after cloning a new repo; `bindle doctor` in the domain folder lists repos still missing it:
```
bindle attach acme ~/acme --writable --repos
```
If you used Claude Code in those repos before bindle, each has its own old memory folder under `~/.claude/projects/`; ask Claude to migrate those too (it follows MIGRATION.md).

**A freelancer with two clients.** Each client gets a folder and a bindle. Switching clients means starting Claude Code from the other folder, which also gives you separate session histories and permissions. In each client's folder, ask:

> "Attach this client's bindle here as writable, and craft read-only."

```
bindle attach ~/clients/acme/.bindle ~/clients/acme --writable
bindle attach ~/clients/globex/.bindle ~/clients/globex --writable
bindle attach ~/bindles/craft ~/clients/acme
bindle attach ~/bindles/craft ~/clients/globex
```

**A client that allows no outside tooling.** Attach only that client's bindle to its folder. If craft is already on there, ask "detach craft here".

**A new machine.** Install the plugin (see [Installing](#installing)), start Claude Code and run `/bindle:onboard`. Say you already have bindles; it asks for each one's git URL and whether it's a global bindle or a domain, clones it into place (a bindle used in many folders to `~/bindles/<name>`, a domain bindle to `<domain folder>/.bindle`) and attaches it. A folder's attach settings stay on that machine, so this is the only setup step. Use `bindle new` only to create a bindle the first time.

**Promoting a lesson.** In the session where you learned it, ask:

> "Promote this lesson to craft."

Claude (the `/bindle:promote` skill) drafts a general rewrite, asks where it should go, and once you approve, puts it there in one step, after a check against the source bindle's private terms, and pushes that bindle when it has sync on, so your other machines get it at their next session start:
```
bindle promote acme draft.md --into craft --name small-prs --description "keep PRs small"
```
The original stays where it was. To send it to a second bindle, promote it again. If a draft names one of the source's private terms, the promotion stops and shows where; that's a prompt to check, not a wall. If the term is fine to share (a public name, or a target that's yours alone), say so and Claude allows it for that promotion (`--allow <term>`). A possible secret is the one hard stop: take it out, and keep it in a password manager or vault. To improve something already promoted (say, a craft skill you noticed was wrong while using it at work), ask "update small-prs in craft": you see a diff against the current version, and on approval it's replaced with `--replace` (git history keeps the old one). Nothing is ever replaced without that flag.

**Changing anything in an explicit-writes bindle.** A bindle like craft takes only promoted material, so it's read-only in every folder; ask for any change from any session ("add this rule to my craft", "remove the old-lesson memory from craft") and Claude does it through promotion (with craft as both source and target when nothing comes from another domain). Besides memories, skills and commands, `--kind file` reaches any other file by its path in the target (`rules.md`, `agents/reviewer.md`, `memory/machines/work-mac.md`; no index line), and `--remove` takes an item out, with its index line for a memory. Both are checked and committed like any promotion, and both work only on a bindle on this machine. Dot files work too (`.gitignore`, an editor's settings folder). A file that acts in every session where the bindle is on (`.claude/`, `.claude-plugin/`, `.mcp.json`) needs a yes first: `--allow <path>`. Only git's folder and bindle's own files (`bindle.json`, `private-terms.txt`, `hooks/`, `outbox/`) are out of reach.

**A reminder for another domain.** Working in one client's folder and remember something for another? Ask:

> "Remind me in globex to send the March invoice."

It's promoted as a note (`--kind note`): checked against this domain's private terms like anything else, then added to the other bindle's `notes/inbox.md` with the date and where it came from. The next session there shows how many notes are waiting as it starts, and Claude brings them up. Only notes promotion added are counted (headings like `## 2026-12-07 · from acme · invoice`), so the domain's own notes in the same file aren't. When the target isn't on this machine (a client whose bindle lives on another laptop), the approved draft waits in the source's outbox (`bindle outbox add`); on the machine where the target lives, ask "collect what acme has for globex" (`bindle collect`).

**Sharing your toolkit.** Keep finished, general skills in a bindle that only takes promoted material, and share its repo:

> "Make a bindle called craft I can share, that only takes promoted material."

```
bindle new craft --at ~/bindles/craft --audience shared --writes explicit
```
Anyone with access can install it as an ordinary plugin, with no bindle needed:
```
/plugin marketplace add git@github.com:you/bindle-craft.git
```

**Writing your global bindle with real history at hand.** Work on it (here, craft) in its own folder, where its files are editable. To draw on what actually happened at work while keeping the skills general, ask in a session started from `~/bindles/craft`:

> "Attach acme here, read-only."

Its memories are then listed at session start and readable, and locked against edits:
```
bindle attach acme ~/bindles/craft
```
What you write in craft isn't checked against acme's private terms (only promotion is), so keep acme's specifics out of craft's files yourself; craft's `rules.md` is a good place to say so. Now and then, ask Claude to check your bindles for leaks (`bindle leaks`): it finds each bindle's private terms in the others and says where.

**The same tools on every machine.** Put the domain's MCP servers in its bindle's `.mcp.json` (see [Configuration](#configuration)), with secrets as environment variables; in a session where the bindle is writable, Claude can add them ("add our tracker's MCP server to acme"). On each machine, set the variables once; every folder the bindle is attached to then has the same tools.

**A project that spans domains.** You develop an idea on your own time, then adapt it at work (say, a review checklist you built for side projects, tailored to Acme's codebase). The general part lives in your global bindle (or your personal one); the adaptation lives in Acme's bindle and points to the general part by its path ("builds on `~/bindles/craft/skills/review/`"), never a copy. Nothing specific to Acme crosses into the general part, and each fact has one home: improve the general idea where it lives (promote what you learn at work as a general rewrite), and Acme's version picks it up through the pointer. If you later adapt it for Globex too, its bindle points to the same place.

**Working with a friend on a project.** You each keep your own bindles. Anything you both need goes into the project's repo itself (its `CLAUDE.md` and docs), where it's reviewed like code.
