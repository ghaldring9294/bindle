# bindle design

bindle keeps one git repo per domain (you, an employer, each client), shaped as a Claude Code plugin, and lets each folder you start Claude Code from turn on the domains it needs, with exactly one of them receiving new memories. This document explains why it works that way. For how to use it, see the [README](../README.md); for what changed in each version, the [CHANGELOG](../CHANGELOG.md).

Contents: [Problem](#the-problem) · [Principles](#principles) · [Model](#the-model) · [How each part loads](#how-each-part-loads) · [Memory and sync](#memory-and-sync) · [Promotion](#promotion) · [Safety and its limits](#safety-and-its-limits) · [Implementation](#implementation-decisions) · [Claude Code constraints](#claude-code-constraints) · [Rejected](#considered-and-rejected) · [Prior art](#prior-art) · [Later ideas](#later-ideas)

## The problem

A Claude Code setup accumulates two kinds of value. **Craft** is how you work: skills, habits, methods, lessons about working with Claude. **Context** is what a domain knows: its systems, data, people and decisions.

Craft should travel everywhere you go, in both directions: something learned at a weekend hackathon should help at work on Monday, and a method refined at work should come home.

Context must stay in its domain: an employer's internals don't belong in your personal repo, and one client's knowledge never belongs in another client's folder.

Out of the box, Claude Code keeps memory per folder path on one machine, keeps skills and instructions in one global place, and has no notion of domains. Moving to a new machine means rebuilding, and keeping work and personal apart means care rather than structure.

## Principles

1. **Craft versus context is the line.** Craft travels; context stays in its domain. Work may appear in a personal bindle at a high, public level (the job, interests, product ideas), never as internal knowledge.
2. **Work with how Claude Code is built.** Use its own mechanisms (plugins, `autoMemoryDirectory`, hooks, permission rules) rather than a custom loader. bindle should stay a thin layer that would be easy to remove.
3. **Guardrails, not gates.** The person has direct access to every repo, so they're the one truly enforcing the boundary. bindle makes the right thing the default and mistakes visible. It stops hard only where a mistake can't be undone: a pushed secret, or material crossing between bindles without review. Everything recoverable gets a rule or a warning.
4. **One shape for every bindle.** There's no special personal type. Personal is just the bindle that's yours, the way a freelancer has one per client. A bindle's behaviour comes from two properties and from where it's attached, not from its kind.
5. **The tool holds no hidden state.** The facts live in each bindle (`bindle.json`, its manifests), in each folder's settings, and in Claude Code's own plugin state. `bindle` reads them when it runs, and the tool's repo can be public without learning anything about your domains.
   - **The one index** is `~/bindles/registry.json`, a plain file mapping the names of bindles that live elsewhere (domain bindles) to their paths, so any of them can be found by name from any folder, and recording which folders have a writable bindle (for the session check).
   - It's the single source for where bindles are, `new` and `attach` keep it current, and it's only an index: lose it and attaching each bindle again rebuilds it.
   - Beside it sits one more small file for this machine, `~/bindles/bindle.path`: a single line naming the folder bindle itself is installed in, which each bindle's hooks read to find bindle's code.
   - bindle writes it (the session check keeps it current), and a missing or outdated one is rewritten by the next bindle command.
6. **Secure-first migration.** When moving an existing mixed setup, everything goes into the most restrictive domain first; general pieces are promoted out afterwards, one reviewed item at a time.
7. **Every platform, or not done.** Everything bindle ships works on macOS, Windows and Linux.
   - Unit tests run on all three in CI.
   - What CI can't reach (Claude Code's own behaviour, such as how it resolves paths) gets a manual check on a real machine of each OS before it's called done ([#37](https://github.com/ghaldring9294/bindle/issues/37)), and an assumption in the contract test ([#35](https://github.com/ghaldring9294/bindle/issues/35)).

## The model

**A bindle** is one domain's git repo:

```
bindle.json            name, layout, sync, audience, writes
.claude-plugin/        plugin.json + marketplace.json: the bindle is its own one-plugin marketplace
skills/ commands/ agents/
hooks/                 managed by bindle (run, hooks.json); the hook code itself lives in bindle
memory/                MEMORY.md index + one file per memory
projects/<project>/    memories and notes about one project, with their own index.md
notes/                 notes; notes/scratch/ is ignored by git
rules.md               standing instructions
private-terms.txt      names that must never leave this bindle
outbox/                approved items waiting for a target on another machine
```

**A folder turns bindles on.** Attaching a bindle to the folder you launch Claude Code from writes that folder's `.claude/settings.local.json`.
- Every attached bindle is **on** there: its skills, hooks, rules and memory index load.
- At most one is **writable**: new memories are saved into its `memory/`.
- The rest are **read-only** and locked against Claude's editing tools.
- Switching domains means starting Claude Code from a different folder, which also separates session histories and permissions. The folder is the boundary, and nothing toggles mid-session.

**One writable bindle per folder** is the core structural decision. Every new memory has exactly one destination, so a work session can't save work context into your personal bindle by mistake, and nothing has to decide where each memory goes.

**Two properties per bindle**, in `bindle.json`:

| Property | Values | Meaning |
|---|---|---|
| `audience` | `private`, `shared`, `public` | Who the bindle is for (visibility itself is the git host's setting) |
| `writes` | `implicit`, `explicit` | `implicit` bindles can be a folder's writable bindle; `explicit` ones receive material only through promotion |

| Bindle | audience | writes |
|---|---|---|
| Personal | private | implicit |
| An employer or client | private | implicit |
| A general toolkit (global, or finished tooling to share) | private, shared or public | explicit |

**Projects are organization, not boundaries.**
- A domain usually spans several repos, so memories live at the lowest level that covers everything they're about: only one project means `projects/<project>/`; spanning projects, or domain-wide, means `memory/`.
- A project's index may point to a domain memory rather than copy it.
- Projects have no attach, writable flag or lock of their own.
- This layout is a default, not a rule: bindle doesn't check how memories are organized or what their frontmatter holds, so Claude's own memory behaviour wins.

**Collaborators keep their own bindles.** Working with someone, each person has their own bindles, and whatever matters to both goes into the project repo itself (its `CLAUDE.md`, docs), as reviewed commits. bindle stays one person's layers.

## How each part loads

All verified against Claude Code v2.1.329.

| Part | Mechanism |
|---|---|
| Skills, commands, agents | The bindle is a plugin. `attach` runs `claude plugin marketplace add <bindle> --scope local` and `claude plugin install <name>@bindle-<name> --scope local`, which declare and enable it in the folder's settings. Names get the prefix `<name>:`. |
| Hooks | The plugin's `hooks/hooks.json` runs the bindle's `hooks/run` at SessionStart (twice: session text, and rules, so each has its own output cap) and SessionEnd. `hooks/run` holds no logic: it reads `~/bindles/bindle.path` to find bindle on this machine and runs bindle's hook code (`bin/bindle-hook`) for this bindle |
| Writable memory | `autoMemoryDirectory` in the folder's settings points to the bindle's `memory/`; Claude Code loads its `MEMORY.md` and writes new memories there |
| Read-only memory | The bindle's SessionStart hook prints its `MEMORY.md` into the session |
| Rules | Where the bindle is global, an import in the user `CLAUDE.md` (below). Otherwise the bindle's SessionStart hook prints `rules.md`, framed as standing instructions. Plugins can't carry a `CLAUDE.md`, and imports from outside the launch folder wait for an approval prompt, so a hook is the one mechanism that works for every bindle without prompts or edits to a folder's own `CLAUDE.md` |
| Notes | Not loaded. The writable bindle's session start says where they are |
| MCP servers | The plugin's `.mcp.json`. Claude Code starts the servers where the plugin is on, expands `${ENV_VAR}` from the machine and `${CLAUDE_PLUGIN_ROOT}` to the bindle, and names tools `mcp__plugin_<bindle>_<server>__<tool>`. Secrets stay per machine as environment variables |
| Read-only lock | `permissions.deny` gets `Edit(//<bindle path>/**)`. An Edit rule covers all of Claude's file-editing tools; Claude Code ignores `Write(path)` rules |

A plugin installed from a local directory runs in place: `CLAUDE_PLUGIN_ROOT` is the bindle's own folder, not a cache. Edits take effect at the next session.

**Always-on rules (`bindle global`).**
- Hook output reaches the main session only: subagents get the user `CLAUDE.md` (with its `@path` imports) and the writable bindle's memory index, but no hook output, so they never see an attached bindle's `rules.md` or read-only memory indexes. And a hook runs only where its bindle is attached.
- Rules meant for every session, subagent and folder (how a person works, kept in a global bindle) therefore go where Claude Code itself loads them everywhere: the user `CLAUDE.md`.
- `bindle global <name>` writes `@<absolute path>/rules.md` and `@<absolute path>/memory/MEMORY.md` into a marked block there for each global bindle, so a global bindle is a portable `CLAUDE.md`: rules that always load, and lessons that load when their index line is relevant.
- Everything outside the block is the person's and stays byte for byte, in its own encoding and line endings.

Details, each from a probe (Claude Code v2.1.331, macOS):
- The file is `CLAUDE.md` in `$CLAUDE_CONFIG_DIR` when that's set, else in `~/.claude` (on Windows, `%USERPROFILE%\.claude`). Claude Code also honours `CLAUDE_CONFIG_DIR` from a settings file's `env`; bindle reads only the environment, and the README says to set it in the shell too.
- The import is an absolute path, written with forward slashes on every OS (a backslash escapes) and spaces escaped. `@~/…` loads as well, but an absolute path also covers bindles that live outside the home folder (a domain bindle can be anywhere).
- At user level, imports from outside `~/.claude` and outside the home folder load without an approval prompt (they load headlessly, where a prompt can't be answered).
- An import from the system temp folder didn't load, for reasons unknown, so contract tests keep their bindles elsewhere.
- Subagents get the `CLAUDE.md` loaded at session start, not a fresh read, so a change applies from the next session.
- The memory index's links are relative, and they resolve from an import: a main session and a subagent each opened a memory file through an imported index with no hint about its folder, so the block holds only the imports (v0.30.0; 0.29.0 imported `rules.md` alone, and `doctor` flags a block that isn't what this bindle writes).
- A bindle's hooks print nothing for a file the user `CLAUDE.md` imports (`rules.md`, the read-only memory index), so nothing loads twice where the bindle is also attached. Known limit: a global bindle that's a folder's writable bindle has its index loaded natively there too, so it loads twice; a global toolkit bindle usually takes explicit writes, so it's never writable.
- The file stays `rules.md`. A bindle's root `CLAUDE.md` is `@AGENTS.md`, guidance for maintaining the bindle itself, which loads as project instructions in sessions opened inside it.
- **The whole bindle (0.37.0, decided 2026-11-25).** Rules travelling without the agents and skills kept beside them made global half a feature, so global also installs the bindle's plugin at user scope (`claude plugin install --scope user`, Claude Code's own mechanism) and `--off` uninstalls it.
  - Probed 2026-11-25: a plugin installed at both user and local scope loads once (its SessionStart hook ran once), and a user-scope plugin's agents are available in a folder where it isn't attached.
  - Its hooks therefore run in every session, which is what keeps it current (below).
  - An `explicit`-writes bindle is never writable, so global also adds its read-only lock to the user settings; promotion is unaffected (bindle writes, not Claude's edit tools).
  - A bindle that can be writable gets no user-level lock, which would block its own writable folder.
  - Names are `<bindle>:<name>`, as where it's attached.
- **Staying current.** With its plugin on at user scope, its own hook pulls it in every session.
  - For one made global before 0.37.0 (imports only), the plugin's session check, which runs in every session, pulls each global bindle that has sync on and whose own hook isn't running in that session (both start together, so two pulls would fight over git's lock), and says in the terminal when a pull fails, when it brought in code, or when a bindle with sync off is behind its remote (as of its last fetch).
  - It never commits: a global bindle may be `explicit`-writes, which is never writable; for one that is, it pushes commits already made (a promotion) and names uncommitted edits (0.35.0).
  - Its pulls aren't written to the bindle's sync log, which reports the bindle's own hook runs.
  - Network calls give up after 5 seconds each, within the session check's 30-second hook.
- **Machine awareness (0.36.0, decided 2026-11-25).** Memories sync to every machine, but some facts hold on only one (found when a "dev machine is a 2015 MacBook, avoid source builds" memory reached an M1 machine).
  - Claude can judge whether a memory applies only if it knows the machine, so the block also holds one line: `This machine: work-mac (MacBookPro18,3, arm64, macOS 26.3)`, followed by the guidance to save what's true everywhere and name the machine for a fact true on only one.
  - The name is the only part a person picks (`bindle machine <name>`, asked in onboarding, and asked once by the session check when unset); it's kept in `~/bindles/registry.json`, bindle's per-machine state, never in a bindle, which would sync it everywhere.
  - Model, architecture (Apple silicon read from `sysctl`, since an x86 Python under Rosetta reports x86_64) and OS are detected.
  - The line goes in the user `CLAUDE.md` rather than hook output because that file is per machine and reaches subagents, and the session check is otherwise silent.
  - A named machine gets the block even with no global bindle.
  - The session check rewrites the line when the name, hardware or OS changes, so `doctor`'s "isn't what this bindle writes" check compares with the line as written.
  - Not planned: a `machine:` filter in memory frontmatter; Claude judges, and that's revisited only if it proves unreliable.
- **`doctor`** flags an import whose bindle moved, was deleted or was renamed (the name no longer finds the bindle at that path), warns when a global `rules.md` and index together pass 12,000 characters, and about a global bindle that's behind its remote.
  - The threshold: every session and subagent loads it, and Claude Code warns when its memory files together pass 40,000 characters; 12,000 leaves room for a project `CLAUDE.md` and a memory index under that.
  - The hook's 9,000-character limit for attached rules doesn't apply to a global bindle.

## Memory and sync

**Sync** is opt-in per bindle (`"sync": true`) and runs from the bindle's own hooks, so it works in any folder where the bindle is attached. The hooks run bindle's code, so bindle must be installed on the machine; where it isn't, the session start says the hooks didn't run.
- **Session start:** in the writable bindle, first commit and push memories an earlier session left (closing the app or killing a terminal can skip SessionEnd); then pull with fast-forward only.
  - A read-only bindle is only pulled, never pushed: its unpushed commits are someone's unfinished work.
  - The exception is an `explicit`-writes bindle, such as a global toolkit (decided 2026-11-25): it's committed only on purpose (a promotion, a hand commit) and no folder writes to it, so nothing else would push it.
    - Sync pushes its commits (with the same fetch and secret check) but never commits, and names uncommitted edits as a problem instead of a bare "pulled", so a half-done change in it isn't mistaken for synced.
    - The session check does the same for a global one.
- **Session end, in the writable bindle only:** commit `memory/`, `projects/`, `outbox/` and `notes/`, fetch, and push.
  - Fetching first is what makes pushing safe: it shows whether the remote's history was rewritten (the usual way to remove a leaked secret), in which case sync pushes nothing and says so instead of putting the old commits back, in every later session too.
    - git's reflog for the remote-tracking ref remembers what the remote once had, so a commit the remote dropped is never pushed or replayed until the person removes it here.
    - Fetching first lets the secret check compare against what the remote really has.
  - If the remote moved, sync rebases onto it, stashing uncommitted work only when none of it is in a file the remote changed, compared without rename detection so a renamed file counts under both names (otherwise the stash could come back as conflict markers); on an overlap it stops and names the files, and if a stash still doesn't apply cleanly it says so.
  - It pushes only the checked branch to its upstream (no tags, whatever `push.default` says).
  - Without a remote it commits locally.
- **A promotion pushes its target** when the target has sync on (decided 2026-12-27).
  - A promotion is a deliberate, reviewed change, unlike an edit sync finds lying in a folder, so there's nothing to wait for.
  - Before 0.43.0 it was committed and left for a later session (the next start for an `explicit`-writes bindle, a session where it's writable for any other), and other machines didn't have what the person had just approved.
  - The rule is also easier to hold: a promotion that says "pushed" is on the remote.
  - It uses sync's own push (fetch first, the secret check, a rebase when the remote moved), so it sends every unpushed commit in the target, which is the one exception to "a read-only bindle is never pushed" for a bindle that isn't `explicit`-writes.
  - With sync off, or when the push fails (offline, a rejected key), the commit stays local and the promotion says how to push it.
- **One change to a bindle at a time** (0.42.2 for promotion; every writer since the release after it). Sync in each session that starts or ends, promotion and `upgrade` all run git in the same bindle, and sessions start side by side (two terminals, a resume). Each takes a lock file in the bindle's git folder first.
  - A command the person asked for waits up to 30 seconds and then refuses, saying why.
  - A hook waits 2 seconds and then skips its sync, noting it in the sync log, because whatever holds the lock is doing the same work or the next session start catches up.
  - A lock older than a minute was left by a run that was killed, and is taken over. The lock names its holder, and a run removes only its own: one paused past a minute (a laptop asleep) finds its lock taken over when it wakes, and must not remove the new holder's.
  - A lock that can't be made at all (a git folder this user can't write to) counts as busy, so it ends within the same wait.
- **Never blocks a session.** Each network call gives up after a few seconds (HTTP on a stalled transfer, SSH on a slow connect, unless the repo or person sets their own SSH command), and a timeout ends git's helper processes too; a session start makes at most two (fetch and push; the pull is then a local fast-forward), within its 20-second hook.
  - A pull is a fetch under that limit, then a local fast-forward with none: cut off mid-merge, it would leave git's index lock and a half-updated tree.
  - A push cut off by the limit is a problem the next session start shows, not "offline": the fetch just before it worked, so the commits are stuck behind a slow push, and offline is reported nowhere. A command the person ran (`sync`, `promote`, `update`) waits up to a minute per network call.
  - The hooks write UTF-8 whatever the machine's code page (Windows), since that is how Claude Code reads them.
  - Being offline (no network, DNS, a refused or timed-out connection) is normal and isn't flagged; anything else, like a rejected key or a missing repository, is a problem.
  - Session end can't show anything, so the next session start shows the problems the last session end logged, including code a rebase brought in.
  - Two sessions syncing the same bindle at once can interleave their log lines, so doctor may show the other run's problems; that's a known limit.
  - Failures go to the bindle's sync log (`git rev-parse --git-path bindle-sync.log`) marked `problem:`; the next session start shows them in the terminal, and `doctor` reports every problem from the latest run, along with unresolved conflicts and a leftover autostash.
  - Sync skips while a merge or rebase is in progress.
- **Indexes merge by union.** Two machines adding memories both append to `MEMORY.md`; `.gitattributes` uses git's union driver for `memory/MEMORY.md` and `projects/*/index.md`, so both lines survive instead of stopping the rebase.
- **Secrets are held back.** A changed file that matches a credential pattern isn't committed, because a pushed secret can't be taken back; the other files still sync, so one false match doesn't stop every memory.
  - Before pushing, sync also checks exactly what the push would send: every file version the remote doesn't have yet, read as committed (so binary files, odd names and personal diff settings can't hide one, and a secret committed by hand doesn't leave even if a later commit removed it), counting only lines the remote's copy of that file doesn't already have (so a merged-in remote file, or a line already there, doesn't block anything).
  - bindle's own files must never look like a secret; a test checks every template file.
  - Known limits, all needing an unusual commit made by hand (sync's own commits hold back any changed file that looks secret): a renamed and edited file is checked whole, so an old secret-like line in it blocks the push; a key and its value on separate lines are caught only in a new file; lines added far apart can together look like a secret.
  - A check that can't run stops the push. That stops the push until the secret is out of those commits (`git reset --soft @{upstream}` and commit again), and `doctor` says how.
  - The check is case-insensitive, matches keywords inside longer names, knows common token formats, and ignores placeholders like `${VAR}`.
- **Only `memory/`, `projects/`, `outbox/` and `notes/` commit automatically** (`projects/` holds most memories, which are about one project).
  - Notes joined in 0.34.0 (decided 2026-11-25): a task note or TODO matters as much as a memory and is just as stale on the next machine if it waits for a hand commit; `notes/scratch/` stays ignored, so drafts never leave the machine.
  - Skills and rules are deliberate work, so automatic sync never ships something half-finished.
  - Without sync, the session start reminds the person about uncommitted work, and flags a note that looks like it holds a secret before it's committed.

## Promotion

Promotion is the only way bindle moves material between bindles, and it has to cross as text the person approved as general.

1. **Draft, in the source domain's session.** The `/bindle:promote` skill drafts a general rewrite of a memory, skill, command or any other file, chosen by the person or offered because its lesson holds outside the domain, shows it beside the original, and asks where it should go. The session knows its own domain, so it's the right place to separate the lesson from the specifics.
2. **Place it, which is code with no judgment.** On approval, `bindle promote <source> <draft> --into <target> --name <name>` checks the draft against the source's `private-terms.txt` (in its name, description, file names and contents) and for credentials, refuses symlinks, confirms the destination is free, copies it into the target, adds an index line for a memory and commits the target.
   - It holds a lock in the target's git folder from the first check to the commit: promotions sent at once would otherwise overwrite each other's index lines and fail on git's index lock (0.42.2).
   - Then it pushes the target, when the target has sync on (see Sync).
   - It's a shell command, so Claude Code's permission prompt shows exactly what moves.
   - The original stays in the source; a second target is a second promotion.
   - A private term in the draft stops it and shows where; the person can allow that term for that promotion (`--allow`), because the check exists to make crossing intentional, not to forbid it (the person has full access to both bindles anyway).
   - A possible secret can't be allowed: once pushed, git history can't take it back.
   - An update to something already in the target needs `--replace`, so nothing is overwritten by accident; `--dry-run` prints the diff the person approves, and the old version stays in the target's history.

**Every change to a read-only bindle goes this way** (decided 2026-11-25). An `explicit`-writes bindle is read-only in every folder, so promotion has to reach all of it, or changes slip in as direct edits.
- `--kind file` places any file by its path in the target (`rules.md`, agents, a file in a memory subfolder), and `--remove` takes an item out, both checked and committed the same way. `--remove` refuses a file git doesn't have: git history is what keeps a removed item.
  - Git's folder and bindle's own files are never a destination, and a path part ending in a dot or naming a Windows device (`nul`, `con`) is refused on every OS: Windows drops the dot, so `.git./config` would be written into `.git`.
- A general kind rather than one kind per part of a bindle, so a new part needs no new kind.
- Promotion can store nearly anything a person's `~/.claude` could hold (decided 2026-11-27: friction is the wrong tool; intent is the point).
- The source can be the target itself (decided 2026-11-28): changing such a bindle's own memory from a folder where it's read-only is an ordinary request, so it's the same reviewed, committed step, minus the private-terms check, since nothing crosses a boundary; the secret check stays.
- Only git's own folder and bindle's machinery (`bindle.json`, `private-terms.txt`, `hooks/`, `outbox/`) stay out of reach.
- Settings, the plugin manifest and MCP servers (`.claude/`, `.claude-plugin/`, `.mcp.json`) act in every session where the bindle is on, so they're a warning the person accepts with `--allow <path>`, like a private term, not a wall.
- Both are for a target on this machine only; the outbox carries memories, skills, commands and notes.

**When the target isn't on this machine,** the approved draft waits instead: `bindle outbox add` runs the same checks, stores it in the source's `outbox/` and records a SHA-256 of the approved content.
- The outbox syncs with the source, so on the machine where the target lives, `bindle collect` treats it as untrusted input: it refuses anything that isn't approved, has changed since approval (the hash), points outside its own folder, or contains links, runs the checks again, places it like `promote`, and removes it from the outbox.
- "Approved" in an item is only a claim (anything that can write files can write one), so collect prints each item's full content (`--dry-run` shows it and moves nothing, so the person can approve first), takes allowed private terms only from its own command line (never from the item), and refuses a description that isn't a single line.
- An outbox normally sits empty; anything in it is waiting to go somewhere.

**Notes for another domain.** A reminder or todo for another domain, thought of while working in this one, is promoted as a `note`: the same checks, then appended to the target's `notes/inbox.md` with the date and the source's name, rather than placed in its memory.
- The target's next session start shows how many are waiting (counting only headings in the form promotion writes, so a domain can keep its own working inbox in the same file), as a visible message: hook text reaches only Claude, which can't speak before the person does.
- Notes cross the same way as everything else because they're the likeliest place for this domain's specifics to slip into another.

No session reads another domain's raw memories; only outboxes are read across bindles, and they hold only reviewed text. An `explicit`-writes bindle receives material only this way.

The leak check is only as good as the term list. `bindle terms` suggests candidates from the domain folder (code finds the names its repos reveal; the person judges which are private), and `doctor` warns when the writable bindle has none. It's a warning, not a refusal, because a personal bindle may have nothing private.

**Leak audit (decided 2026-11-28).** Nothing checks what a session writes into its own writable bindle: a session in one domain with another's code open relies on judgment not to save the other's names.
- A check at write time would fire on legitimate combined work, so the boundary stays a guardrail, and `bindle leaks` audits after the fact: code matches each bindle's private terms against every other bindle's files, and Claude judges the hits with the person.
- It prints only where (bindle, file, line, term), never the surrounding text, so the audit doesn't carry one domain's content into the session running it.
- A hit is a prompt to look: reword it, move it, or leave a coincidence.
- There's no allow list yet; add one only if coincidences get noisy.

**Messages between sessions (decided 2026-11-28).** Claude Code sessions can message each other, so a note can cross from one domain's session to another's with no check.
- The message goes through, without friction; the receiving session is the one to be careful, since a note's content belongs to the sender's domain, not the receiver's to save.
- Where that guidance lives is [#30](https://github.com/ghaldring9294/bindle/issues/30).

## Safety and its limits

| Guard | Covers | Doesn't cover |
|---|---|---|
| One writable bindle per folder | Where new memories go | What a session chooses to write into the writable bindle |
| Read-only lock | Claude's file-editing tools | Shell commands. Claude Code also refuses attempts to work around the lock that way, and bindle doesn't rely on it |
| Promotion (promote, outbox and collect) | Material moved between bindles by bindle | Text a session copies from a read-only bindle's visible memories into its writable bindle's memories |
| Private terms | Names you listed | Names you didn't list. It's a backstop, not a guarantee |
| Leak audit (`bindle leaks`) | Listed names that reached another bindle by any route, when you run it | Anything between runs; names you didn't list |
| Secret check | Common credential formats in files that would be committed | Novel formats; anything in ignored files (which never leave the machine) |
| Enclosing-repo exclude | A bindle inside a project repo being committed by `git add -A` there | A bindle deliberately tracked there (`doctor` warns) |
| Trust warnings | Code a read-only bindle runs beyond bindle's own hooks (extra hooks, servers by name, executables), and pulls that change such code | Instructions in skills and rules, which are trusted like any plugin's |

Trust warnings row: `attach` and `global` also list the skills, agents and commands a bindle brings, for information (decided 2026-11-27: turning one on should be a choice made knowing what it brings, with `--dry-run` to see it first).

A read-only bindle is **visible, not sealed**: its rules and memory index are shown in sessions where it's attached. So attach a bindle only to folders whose domain may see it. That's why a personal bindle stays off at work, and a global toolkit holds only general material.

**bindle never touches remotes.** Where a bindle lives (which host, whose account, public or private) decides who can read a domain's context, so it's the person's call alone. The cost is that a bindle with no remote quietly stays on one machine ([#28](https://github.com/ghaldring9294/bindle/issues/28)).

## Implementation decisions

- **Portable by construction.**
  - Hooks run through `hooks/run`, a small bash script that finds bindle and starts its `bin/py`, which picks a working Python (Claude Code runs hook commands in Git Bash on Windows, which git brings).
  - Lock rules use Claude Code's POSIX path form, where Windows drives become `/c`.
  - Files are always written UTF-8 with LF, and `.gitattributes` keeps them LF on Windows checkouts, since CRLF breaks bash scripts and made git misread `.gitignore`.
  - On Windows, Claude Code reads `settings.local.json` in the launch folder rather than at the repo root.
  - MCP servers are different: Claude Code starts them from the Windows PATH through `cmd.exe`, not Git Bash, and Git for Windows puts only `git.exe` on PATH, not `bash.exe`.
    - So the plugin's `.mcp.json` names `bin/py` with no extension and no `bash` in front: macOS and Linux run it through its shebang, and Windows finds `bin/py.cmd` through PATHEXT.
    - An earlier `bash bin/py` failed on every Windows machine whose PATH lacked Git's `bin` folder.
- **One implementation.** `bindle/hook.py` runs the hooks and holds the writable check, sync and the secret check. The CLI imports the same module, and every bindle's hooks run it through `bin/bindle-hook`, so they can't disagree.
  - It reads settings as JSON and compares resolved paths.
  - An earlier version had bash hooks beside a Python CLI; they disagreed on paths with accents and on non-ASCII file names.
- **Managed files are byte-identical copies, and hold no logic.** Each bindle carries `hooks/hooks.json` and `hooks/run`.
  - `doctor` flags a copy that differs, and `upgrade` replaces it.
  - `hooks/run` only finds bindle on this machine (it reads `~/bindles/bindle.path`) and hands over to bindle's hook code; when it can't find bindle it says so and the session goes on. It says so at session start as a `systemMessage`, which Claude Code shows in the terminal; a hook's stderr is shown nowhere when the hook exits 0, and a machine that pulled an upgraded bindle before updating bindle would otherwise lose rules, memory and sync without a word. It looks for `bindle.path` where bindle writes it: `$BINDLE_HOME`, or `bindles` in the home folder, which on Windows is `%USERPROFILE%` even when bash's `$HOME` is elsewhere.
  - So a new release of bindle reaches every bindle as soon as bindle's plugin updates, and the managed files rarely change.
- **The hook code lives in bindle, not in each bindle (decided 2026-12-27).** Until then every bindle carried its own copy of the hook code, so that a bindle worked on a machine without the bindle tool.
  - The price was that most releases needed `bindle upgrade` in every bindle, then a push and a pull on every machine.
  - In practice the person always installs bindle's plugin alongside their bindles, so that goal was dropped in favour of painless upgrades.
  - Each bindle still has its own hooks, so each keeps its own output cap; only the code moved.
  - `bindle.path` is written by the copy of bindle that Claude Code runs: the session check and `install` always write it, and any other command writes it only when it's missing or names a folder that's gone, so running bindle from a development clone doesn't point every bindle at that clone.
  - Known lag: after the plugin is updated by hand, hooks use the previous copy for one more session, because the session check and the hooks start at the same time.
  - A bindle not yet upgraded keeps running its own old copy until `bindle upgrade` removes it.
- **`upgrade` never overwrites a bindle's own files.** It replaces managed files, removes obsolete ones, adds template files a bindle has never had (one deleted from its history stays deleted; in a shallow clone, where history is incomplete, it adds none), appends missing template lines to `.gitignore` and `.gitattributes`, stamps the layout version, and commits only what it touched.
- **`upgrade` never goes backwards.** It records the bindle version that wrote the files (`bindle_version` in `bindle.json`).
  - A copy of bindle that holds unreleased changes (entries under Unreleased in the changelog) records one patch past its release (decided 2026-12-27). It still carries the release's number, and stamped with that, a bindle it upgraded looks old to the release itself on another machine, which puts the old files back; the two machines then undo each other at every sync.
  - `update` reads a bindle's `bindle_version` after pulling it, not before: the pull may be what brought a newer bindle's upgrade.
  - An older copy of bindle on another machine sees newer files as drift; upgrading from it would put old hooks back and sync would spread them, so `upgrade` refuses (`--all` skips that bindle, upgrades the rest and exits with an error) and `doctor` and the session check say to pull bindle instead.
- **A locked bindle is upgraded by the person.** Where a bindle is read-only, Claude can't change it, including through `bindle upgrade` in the shell. `doctor` prints the exact command to run.
- **`bindle.json` marks a bindle** and carries a layout number, so tools can tell a bindle from any other plugin and migrate old layouts.
- **`attach` refuses a folder inside another git repo,** because Claude Code reads `settings.local.json` at the repo root.
- **`detach` leaves the marketplace declared,** because removing a marketplace in Claude Code is machine-wide and would break other folders.
- **One attach, one detach.** A bindle leaves three traces in a folder's settings (plugin, lock, memory folder), and every command reads and changes them through `bindle/folders.py`. Each used to handle its own cases, so a state one command could create (a memory folder left set after its bindle was gone) was one no other command could clear. `detach` now removes whatever is left of a bindle, live, gone or renamed in place, and a memory folder that no longer exists never blocks a writable `attach`: it holds nothing to protect. Two limits keep that from reaching too far. A memory folder that still exists is the person's own setting, so only its exact path detaches it, never a name that happens to match. And a path written for another operating system can't be checked from here (a folder shared between Windows and WSL holds the other side's live path), so it counts as in use: attach refuses and names the detach.
- **`bindle new` inside a project repo** adds the bindle to that repo's `.git/info/exclude`, never the team's `.gitignore`.
- **`update` pulls, then hands over.** It fast-forwards bindle's own clone to the newest release tag (never merging over local changes), then runs the freshly pulled `bindle` to refresh the install and upgrade every bindle, so the new code and templates do the work, not the copy already loaded.
  - It moves to the newest release tag on the branch, not the branch's tip (decided 2026-12-27): main holds merged changes that aren't released yet, a plugin install only updates when the version changes, and both kinds of install should run the same thing. A clone already past the newest release was moved there on purpose and is left alone.
  - A plugin installed fresh between releases still gets main as it is, labelled with the last release: Claude Code installs from the marketplace's branch, and only updates wait for a version change. That's accepted; the stamp one patch past the release (above) keeps such a copy and a released one from undoing each other's upgrades.
  - It pulls each bindle (fast-forward only) before upgrading it and skips one it can't bring up to date: two machines upgrading their own copies make competing commits of the same change, and then neither pulls cleanly.
  - A pull that would overwrite an uncommitted change is refused by git, leaving the change as it was.
  - It pushes each bindle it upgraded that has sync on, unless told `--no-push`. Pushing used to be the person's call every time, and an upgrade left unpushed is how two machines came to make the same upgrade commit. A bindle with sync off is one its person pushes by hand, perhaps holding commits back, so it stays their call (`--push`). It is sync's own push (fetch first, the rewritten-history check, the secret check), since it sends every unpushed commit in the bindle, not only the upgrade's.
  - An update is only the update: it commits the managed files and nothing else, so unsaved memories and notes are left for sync.
  - The session check's notice carries the offer Claude should make (update now, then restart), so a person gets it in any session, not only one where Claude has read `/bindle`. It offers; it never updates unasked, since an update pushes and ends with a restart.
- **`install` only links** the CLI onto `PATH`; the plugin provides `/bindle`, `/bindle:promote` and the session check.
  - `--cleanup` removes what the pre-plugin install put in `~/.claude`: links into bindle's old `global/` folder (dangling since the move) or copies it marked, never anything else there.
  - `doctor` warns when those remain, and when bindle's own plugin isn't enabled, since adding its marketplace alone doesn't install it.
  - bindle never takes over `CLAUDE.md`: `bindle global` writes only its own marked block in the user `CLAUDE.md`, and refuses a file whose block markers are broken or that isn't UTF-8 (or UTF-16 with a byte-order mark).
- **The session check warns only inside domains.** Claude Code doesn't read a parent folder's settings, so a session started in a repo inside a domain folder misses the domain's bindle and writes memories to the default folder.
  - The check warns there and nowhere else: a warning in every folder without a bindle (home, downloads, a cloned project) would be skipped, including the one time it matters.
  - Domain folders are the ones attached writable, recorded under `domains` in the registry by `attach` and removed by `detach`.
- **The session check also says when bindle needs updating,** in any folder, because it appears only while something is due: a newer release tag than this copy (pull, then upgrade), or a bindle whose managed files differ from the template.
  - Nobody pulls a tool unprompted, and a bindle whose managed files changed keeps its old ones until upgraded.
  - Tags are fetched in a detached background process at most once a day, so no session waits on the network; git's own `FETCH_HEAD` records when, so bindle keeps no state for it.
- **Agents are told the rules where they work:** an `AGENTS.md` in the tool's repo and in every bindle, and one line per bindle at session start saying whether it's writable or read-only.

## Claude Code constraints

These shape the design and are worth knowing if you change it:
- **`settings.local.json` is read at the git repo root,** even when launching from a subfolder. A folder of repos works as a domain root; a repo containing other repos doesn't.
- **Only the first 200 lines or 25 KB of `MEMORY.md` load.** Memory files load on demand when the index points to them.
- **Hook output is capped at 10,000 characters per command,** with no setting to raise it. Rules and read-only memory indexes have to fit, and `doctor` warns when they don't.
- **SessionStart hooks run again on resume,** and hooks for the same event run in parallel, which is why pulling and printing happen in one command.
- **A local-scope plugin install is still recorded at machine level.** "Local" decides where it's enabled, so each machine runs `attach` once per folder.
- **Imports in a project's `CLAUDE.md` from outside the launch folder wait for a one-time approval** and don't load headlessly. Imports in the user `CLAUDE.md` don't.
- **Hook output reaches the main session only.** Subagents get the user `CLAUDE.md` and its imports, as loaded at session start, and the writable memory index.
- **A repo's own instructions load when its files are touched** (probed 2026-12-01, Claude Code 2.1.334): its root and nested `CLAUDE.md` and path-scoped `.claude/rules/` files, in a session started inside the repo or in a folder above it, and in subagents. bindle doesn't load these itself.
- **A PostToolUse hook on Read fires inside subagents too,** with `agent_id` and `agent_type` in its input, and its `additionalContext` reaches the model there: the one way found to give a subagent context after it starts.
- **No project instructions load for a repo under the system temp folder** (`/private/tmp`), not even its root `CLAUDE.md`; the same repo under the home folder loads everything. Keep test bindles and repos out of it.

## Considered and rejected

- **A symlink farm and copied memory** (the first prototype). Copies drift, symlinks into `~/.claude` fought Claude Code's own layout, and plugins plus `autoMemoryDirectory` now do it natively.
- **Rules through a project's `CLAUDE.md` imports:** these need approval when they come from outside the folder, and they would edit a folder's own `CLAUDE.md`, which may be a team's committed file. The user `CLAUDE.md` has neither problem, which is why `bindle global` uses it for rules meant for everywhere.
- **A personal bindle installed at user scope** (on everywhere): it's all or nothing, it would load personal memory into every folder including clients', and it skips the lock and the writable setting. Attaching per folder keeps one mechanism.
- **An inbound check that blocks domain terms from entering personal:** it can't tell an allowed "I work at Acme" from internals, so it would either block allowed content or be pruned into uselessness. A work detail in a private repo is recoverable. A rule in personal's `rules.md` addresses it instead.
- **Shared team memory:** several people's sessions writing one bindle makes agents steer each other with unreviewed memories, and it competes with the repo's own docs. Knowledge a team shares belongs in the project repo.
- **Organizing memories into type folders:** an early A/B showed no quality or cost gain over Claude Code's native flat index, and forcing one structure across projects isn't a goal.
- **Hard-blocking extra code in shared bindles:** warnings fit the guardrails principle, since the person may well have written that code.

## Prior art

The problem is common; the domain boundary is rarely the focus. These are surveyed briefly, not vetted.
- **Claude Code** has no built-in memory sync; feature requests note that memory is keyed to absolute paths. `autoMemoryDirectory` is the native lever.
- **Sync everything to one private repo** ([claude-sync](https://github.com/renefichtmueller/claude-sync), git-based global memory, hook-based pull/push): portable, but one store with no boundary.
- **Closest in spirit:** [dotai](https://pypi.org/project/dotai-cli) (personal context in its own folder, never writes team files), [dotagents](https://pkg.go.dev/github.com/yourconscience/dotagents) (public tool and private config as separate repos), agentic-stack (a portable `.agent/` folder with layered memory), skills shared across agents through chezmoi.
- **Separate config directories per life** (`CLAUDE_CONFIG_DIR`, separate machines): a hard boundary, but nothing carries craft across.

What bindle adds: the structure decides where things go (one repo per domain, one writable bindle per folder) and checks what leaves (reviewed, leak-checked promotion), while what goes into a bindle is up to the person and the rules. Craft versus context is decided at promotion, by a person reviewing a general rewrite, so methods travel and each domain's knowledge stays put.

## Later ideas

Not needed for 1.0; recorded so they aren't lost.

- **Per-repo notes loading automatically** (a repo's `CLAUDE.local.md` importing its `projects/<repo>/` index), with projects identified by their git remote rather than their path, so the same repo at a different path finds the same notes.
- **Skill addendums:** how a domain's short addendum tailors a general skill from a global bindle (a skill that references the base one, or a file the base skill looks for).
- **More guardrails in the same spirit:** warn when a bindle's remote isn't on its domain's host; warn when a project's private files are committed to a team repo.
- **Freshness stamps for derived docs:** record the commit a doc was built from, and use `git diff` to say whether it's stale.
- **`bindle rename`:** documented as manual steps instead, since a rename touches every folder a bindle is attached to.
