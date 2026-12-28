# Changelog

One entry per release; changes merged since the last one are under Unreleased. "Run `bindle upgrade`" means the files bindle manages inside every bindle changed: after `git pull` here, run `bindle upgrade <bindle>` (or `bindle upgrade` in a folder to upgrade every bindle attached there), then push each bindle. `bindle doctor` tells you when one is due.

## Unreleased

No `bindle upgrade` needed.

- **One description of a bindle's layout.** The design doc and the reference each kept the folder tree by hand, and they had started to differ; the design doc now links the reference's and keeps only the two decisions behind it.
- **The reference's layout names every file a new bindle holds.** It left out `CLAUDE.md`, `README.md`, `.gitignore` and `.gitattributes`.
- **Tests keep four hand-kept copies in step with the code:** the reference's layout against the template, the character limits in the docs against the code's, the folders sync commits, and the install steps in the README against the reference.

## 0.44.1 (2026-12-27)

No `bindle upgrade` needed.

- **Claude's guides point at where things are.** `/bindle` sent a rename to a README section that had moved to the reference, the migration guide cited the README for a safety note that lives in the reference, and `/bindle:docs` didn't link the reference at all. All three are fixed, and a test now fails when a guide cites a section its doc doesn't have.
- **"Ask choices as a select" reads the same in all four places** (`/bindle`, the promote and onboard skills, the migration guide); onboarding's copy had drifted. A test keeps them identical.
- **Docs-only pull requests get a CI run.** They were skipped to save Actions minutes while the repo was private, so the tests that check the docs never ran on the changes most likely to break them.

## 0.44.0 (2026-12-27)

No `bindle upgrade` needed.

- **A session offers the update.** When a new release is out, or a bindle is due for an upgrade, the session check's notice now tells Claude to offer it, in any session; before, that depended on Claude having read `/bindle`. One yes runs `bindle update`, then you restart Claude Code.
- **`bindle update` pushes the upgrades it makes.** It pushed only with `--push`, so an upgrade often stayed on one machine and another machine made the same commit. It now pushes the upgrade for every bindle with sync on, along with any commits there not yet pushed, and still names the push command for one with sync off (`--push` pushes those too; `--no-push` pushes none). An update is still only the update: it commits the files bindle manages and nothing else, so unsaved memories and notes are never committed by it.
- **The suggested machine name is never a factory hostname.** On a computer still called `MSI` or `DESKTOP-4F2K9QX`, bindle suggested that as the machine's name (`bindle machine msi`), which names the maker, not the machine. It now asks for a name without suggesting one, and a hostname a person chose (`desktop-office`, `thomas-laptop`) is offered as it is.
- **`--repos` says which repos it left alone.** `attach --repos` and `detach --repos` skip a repo that is itself a bindle, since a bindle holds its own domain's memory, but did so without a word, so it looked done. They now name each one and say how to change what's on there.
- **A folder can no longer get stuck between attach and detach.** With a bindle's plugin gone and only its memory folder still set, `attach --writable` refused ("already writes memories to …"), `detach` said nothing was attached, and `doctor` named the problem with no fix. Now a memory folder that no longer exists doesn't block a writable attach (attach replaces it and says so); `detach` clears whatever is left of a bindle, by its name, its path or its memory folder, including one renamed in place; the refusal and `doctor` both print the command. A memory folder that still exists is cleared only by its exact path, and one written for another operating system (a folder shared between Windows and WSL) blocks an attach until you detach it, since it may be in use on that side. Attach, detach and doctor share one implementation (`bindle/folders.py`).
- **`bindle detach` frees a folder whose bindle was on a Windows path.** A folder copied from Windows to macOS or Linux (or opened in WSL) keeps its Windows paths in its settings. Detaching the bindle by that old path removed the plugin but left the memory folder set, so `bindle attach --writable` kept refusing with "already writes memories to C:\…". Detach now clears it.

## 0.43.2 (2026-12-27)

No `bindle upgrade` needed.

- **Windows: `bindle update` no longer stops halfway.** Run from Claude Code or with its output piped, the `bindle` command wrote in the machine's code page and failed on a character outside it. `update` relays Claude Code's own output, which carries a tick, so it stopped with a traceback after upgrading and pushing the bindles and before refreshing each global bindle's plugin and the machine line. Output that isn't going to a terminal is now UTF-8.

## 0.43.1 (2026-12-27)

No `bindle upgrade` needed. The rest of what a review of the code found ([#53](https://github.com/ghaldring9294/bindle/issues/53)).

- **Windows: rules and the memory index reach the session intact.** A bindle's hooks wrote their output in the machine's code page, not UTF-8: a dash arrived garbled, and an arrow or a tick made the hook fail, so the session got no rules or memory index from that bindle. The MCP server and the session check read their input the same way, so a folder or name outside ASCII was mangled.
- **A push that is cut off is reported.** A hook gives a push a few seconds so a session never hangs. One that took longer (a slow connection, a lot to send) was logged as "offline", which nothing reports, so the commits stayed local without a word. It is now a problem the next session start shows, and `bindle sync`, `promote` and `update --push` wait up to a minute.
- **A pull can't be cut off mid-merge.** The time limit now covers only the fetch.
- **Promotion.** Promoting a skill onto itself with `--replace` deleted it; it is refused. `--remove` refuses a file git doesn't have, which it would have deleted for good. A memory whose description mentions another memory's file no longer loses its index line when that one is promoted or removed. A description must be one line and is checked for secrets. Replacing with exactly what is there no longer says "Not committed".
- **`bindle update` carries on past a bindle with a newer layout** and upgrades the rest; before, it stopped for all of them.
- **`bindle detach` from a folder the bindle isn't attached to says so**; before, it reported success and created a settings file there.
- **Settings files.** One holding something other than a JSON object is refused with a reason, not a traceback. Files bindle writes are replaced whole, so a crash mid-write can't leave `settings.json` half-written.
- A hook exits quietly when git isn't on its PATH.

## 0.43.0 (2026-12-27)

Run `bindle upgrade` (once per bindle, or `bindle update --push`, which does every bindle), then restart Claude Code.

- **Most releases no longer need `bindle upgrade`.** Until now every bindle carried its own copy of the code its hooks run, so nearly every release meant upgrading each bindle, pushing it, and pulling it on every other machine. That code now lives only in bindle. Each bindle keeps a small `hooks/run` that finds bindle on the machine and starts its code, so updating bindle's plugin is enough for a new release to reach all your bindles. This one last upgrade swaps the old copy (`hooks/bindle_hook.py`) for the new `hooks/run`; a bindle you haven't upgraded yet keeps working as before. What changes for you: bindle's plugin must be installed on every machine where you use a bindle (a bindle no longer works on a machine without it). Where it isn't found, the session start says in the terminal that the bindle's hooks didn't run and the session goes on; install or update bindle's plugin and start a new session. bindle records where it is installed in `~/bindles/bindle.path` and keeps that file current itself. Update bindle on every machine before you upgrade any bindle: sync pulls an upgraded bindle by itself, and a machine still on an older bindle then gets no rules, memory or sync from it (and that notice at each session start) until bindle is updated there. ([#49](https://github.com/ghaldring9294/bindle/issues/49))
- **Sessions starting at once no longer trip over each other.** Sync at session start and end, promotion and `bindle upgrade` now take the same lock in a bindle before changing it. Two sessions starting together used to commit, rebase and push the same bindle side by side, and one could report a sync problem for nothing. A hook that finds the bindle busy skips its sync and the next session catches up; a command waits up to 30 seconds, then says the bindle is being changed. ([#46](https://github.com/ghaldring9294/bindle/issues/46))
- **A plugin install hears about new releases.** The session check's "a release is available" notice read git tags in bindle's own folder, and a plugin install is a copy without git, so the plugin could sit on an old version with nothing saying so. It now asks bindle's remote for its release tags in the background, at most once a day (it only reads; nothing in Claude Code's plugin folders is changed). ([#26](https://github.com/ghaldring9294/bindle/issues/26))
- **`bindle update` installs the newest release.** In a clone it moved to the tip of the main branch, which from now on can hold merged changes that aren't released yet, so a clone would have run them while an installed plugin waited for the release (a plugin updates only when its version changes). It now moves to the newest `vX.Y.Z` tag. A clone you moved past the release yourself stays where it is.
- **`bindle update --push` pushes the way sync does.** It ran a bare `git push`, which sent every unpushed commit in the bindle without the fetch, the rewritten-history check and the secret check. It now uses sync's push and says why when it doesn't push.
- **`bindle update` no longer undoes an upgrade from a newer bindle.** It read each bindle's version before pulling it, so an upgrade the pull had just brought looked like an old bindle, and this copy put its older files back and pushed them.
- **Promotion: three checks that could be passed on Windows.** A file name ending in a dot (`.git./config`, `bindle.json.`) or naming a device (`nul`) is refused: Windows reads it as the protected name, and it replaced the target's git config. A UTF-16 draft is read as text by the private-terms and secret checks; before, it passed both. A byte-order mark in `private-terms.txt` (PowerShell 5.1 writes one) no longer disables the first term.
- **`collect` no longer delivers a note twice** when the source bindle was busy: it delivered, failed to clear the outbox, and delivered again on the next run.
- **A promotion is pushed at once.** `promote` (and `--remove`, and `collect`) now pushes the target bindle after committing, when the target has sync on, and says "Pushed <bindle>". Before, the commit waited for a later session: the next session start for a bindle that takes explicit writes (craft), or a session where the target is writable for any other, and until then your other machines didn't have what you'd just approved. It uses sync's own push (fetch first, the secret check), so it sends every unpushed commit in that bindle. With sync off it's left for you to push, as before; if the push fails (offline, say), the promotion still lands and says how to push it.

## 0.42.2 (2026-12-27)

No upgrade needed. Run `bindle update`, then restart Claude Code.

- **Promotions at once all land.** Several promotions into one bindle at the same time (Claude sending three `promote` calls in one turn) could leave changes uncommitted ("commit by hand") and drop memory index lines: each read the index and wrote it back, and they raced for git's index lock. `promote`, `collect` and `outbox add` now take a lock in the bindle's git folder for the write and the commit, so they run one after another. A lock left by a killed run is taken over after two minutes. ([#25](https://github.com/ghaldring9294/bindle/issues/25))

## 0.42.1 (2026-12-26)

No upgrade needed. Run `bindle update`, then restart Claude Code.

- **The bindle tools say which folder they act on by default.** Each tool's `folder` now reads "the folder this session started in, which the server runs from; pass it whenever the request is about another folder" instead of "cwd", and `/bindle` says the same. Left out, the tool acts on the session's start folder even when the request was about another one (#24).
- **A test runs the server from an unrelated folder** and checks that `doctor` and `detach` act on the folder passed, not the server's own.

## 0.42.0 (2026-12-07)

No upgrade needed. Run `bindle update`, then restart Claude Code, for the new skill.

- **New skill: `/bindle:memory-audit`.** Ask Claude to "audit my memories": a script measures a bindle's (or any folder's) memories, Claude judges each against "would a future session act differently without it, and couldn't it find it quickly in code, docs or a ticket?", proposes keep, trim, merge, prune or promote in a worksheet in the bindle's `notes/memory-audit-<date>/`, and changes nothing until you approve.
- **`bindle doctor` points to it.** Its warnings about a large global `rules.md` and memory index, and about a read-only memory index too long for the hook, now suggest the audit; so does `bindle global`.
- **Onboarding shows isolation instead of only telling.** The demo step says when your own `~/.claude/CLAUDE.md` (Claude Code's global layer) still loads everywhere, offers a 30-second check (remember something in the demo folder, ask about it elsewhere), and frames migration as finishing the separation.
- **Docs:** MIGRATION.md ends with an optional memory audit; the reference has a new scenario, "A project that spans domains" (pointers, never copies).

## 0.41.7 (2026-12-07)

No upgrade needed. The README is shorter and leads with why bindle exists, in its author's words; the terms table and the employee scenario moved to the reference.

## 0.41.6 (2026-12-07)

Run `bindle upgrade` (the managed hook changed).

- **The session start counts only notes sent from other domains.** It counted every `## ` heading in `notes/inbox.md`, so a domain that keeps its own working inbox there was told about notes that didn't exist, every session. Now only headings in the form promotion writes (`## <date> · from <bindle> · <name>`) count; notes already sent keep counting.

## 0.41.5 (2026-12-05)

No upgrade needed. For contributors only.

- **Open work moved to [GitHub issues](https://github.com/ghaldring9294/bindle/issues);** PLAN.md is retired. Its decisions moved to docs/design.md (cross-platform principle, remotes, the leak audit's allow list, messages between sessions, probe results under Claude Code constraints); release history is this file.

## 0.41.4 (2026-12-05)

No upgrade needed.

- **`bindle update` follows a rewritten history.** When bindle's history on GitHub is rewritten, a clone that's clean and has nothing unpushed is reset to match instead of refusing to pull; a clone with commits of its own still refuses, as before. The release check fetches tags with `--force`, so retagged releases replace the old ones.
- **The README says what to do if an update fails** (reinstall the plugin, or reset a clone).

## 0.41.3 (2026-12-01)

No upgrade needed. For contributors only.

- **`.claude/settings.local.json` is ignored in this repo,** so a contributor's per-folder settings (personal paths) can't be committed.
- **AGENTS.md explains the failing `bindle` project MCP server** in a clone of this repo: decline Claude Code's prompt to enable it; the installed plugin already provides the server.

## 0.41.2 (2026-12-01)

No upgrade needed.

- **README rewritten problem-first.** It opens with the three gaps bindle fills (across repos, across machines, across domains), then install, getting started (now with `--repos`), how it works, and a new section on moving from a single `CLAUDE.md`. Install details and most scenarios moved to `docs/reference.md` (new Installing and Scenarios sections); nothing was dropped.
- **No bindle name is special.** The docs describe a global bindle with explicit writes, not "craft"; craft is only the example name. Onboarding now asks what to call that bindle, suggesting `craft`. After the first rule, it suggests turning on explicit writes for a bindle that will replace your `CLAUDE.md`, and leaves the choice to you.

## 0.41.1 (2026-11-30)

Run `bindle upgrade`: the sync hook inside every bindle changed.

- **Sync no longer stalls on memories moved or removed with git.** A `git mv` or `git rm` in `memory/`, `projects/` or `notes/` stages a deletion, and sync's `git add` of that path failed the whole commit ("commit failed"), so nothing synced until someone committed by hand. Sync now stages only paths git can add, and commits a move's old path with its new one.

## 0.41.0 (2026-11-28)

No upgrade needed. Run `bindle update`, then restart Claude Code.

- **`bindle leaks`: an audit for what slipped through.** Nothing checks what a session saves into its own bindle, so a session in one domain with another's code open could save that domain's names in its memories or notes. `bindle leaks` (or ask Claude to "check my bindles for leaks") looks for each bindle's private terms in every other bindle's files and prints where only (bindle, file, line, term), never the text around it.

## 0.40.1 (2026-11-28)

No upgrade needed. Run `bindle update`, then restart Claude Code.

- **`update` through Claude shows everything.** Run as the MCP tool, it showed only its first line ("already up to date"); the rest (the install refresh, each bindle's upgrade, the plugin update) went to the server's raw output instead of the result. It's all in the result now.

## 0.40.0 (2026-11-28)

No upgrade needed. Run `bindle update`, then restart Claude Code.

- **Promote within one bindle.** Source and target can be the same bindle, so changing craft's own memory, rules or skills from a folder where it's read-only is one reviewed, committed step. Nothing crosses a boundary, so the private-terms check is skipped; the secret check, `--replace` and `--dry-run` still apply. Before, it refused with "Source and target are the same bindle", and you had to name an unrelated bindle as the source.

## 0.39.1 (2026-11-28)

No upgrade needed. Run `bindle update`, then restart Claude Code.

- **`promote --replace` updates a memory's index line.** With `--description`, the line is rewritten in place (others untouched), and `--dry-run` shows the change. Without one, the line stays as it was. Before, a replaced memory kept its old index line, so the index could advertise what it no longer said.

## 0.39.0 (2026-11-27)

No upgrade needed. Run `bindle update`, then restart Claude Code.

- **`attach` and `global` say what loads.** Both list what the bindle brings: the size of its rules and memory index, its skills, agents and commands by the names Claude uses (`craft:ticket`), and any code it runs beyond bindle's own hooks, with MCP servers named. Code is a warning only for a read-only bindle; the rest is information.
- **`--dry-run` for `attach` and `global`** shows that list and changes nothing, so you can see what a bindle brings before turning it on.

## 0.38.0 (2026-11-27)

No upgrade needed. Run `bindle update`, then restart Claude Code.

- **Promotion takes dot files.** `--kind file` now places `.gitignore`, an editor's settings folder (`.obsidian/app.json`) and anything else a `~/.claude` could hold. Files that act in every session where the bindle is on (`.claude/`, `.claude-plugin/`, `.mcp.json`) stop with a warning; pass `--allow <path>` to place or remove them anyway. Only git's folder and bindle's own files stay out of reach.

## 0.37.1 (2026-11-25)

No upgrade needed. Run `bindle update --push`, then restart Claude Code.

- **`bindle update` updates everything.** It now also updates bindle's plugin, installs each global bindle's plugin at user scope when it's missing (so 0.37.0's `bindle global <name>` rerun isn't needed), and refreshes the machine line, saying when the machine has no name. One command per machine, then a restart.
- `upgrade`'s push hint says the next session start pushes a bindle that takes explicit writes and has sync on (since 0.35.0).

## 0.37.0 (2026-11-25)

No upgrade needed. Run `/plugin update bindle` (or `bindle update`), then `bindle global <name>` again for each global bindle (`doctor` names them), and restart Claude Code.

- **Global brings the whole bindle.** `bindle global` also installs the bindle's plugin at user scope, so its agents, skills and commands are on in every folder (as `<bindle>:<name>`) and its hooks run in every session; `--off` uninstalls it. Where it's also attached, Claude Code loads it once.
- **Craft is locked everywhere.** A global bindle that takes explicit writes gets its read-only lock in the user settings too. Promotion still changes it; only Claude's edit tools are denied.
- With its plugin on everywhere, a global bindle's own hook keeps it current, so the session check no longer pulls it (two pulls at once would fight over git's lock). `doctor` warns about a global bindle without its plugin.
- The user `settings.json` is now read from `$CLAUDE_CONFIG_DIR` when that's set, as Claude Code does.

## 0.36.1 (2026-11-25)

No upgrade needed. Run `/plugin update bindle` (or `bindle update`), then restart Claude Code.

- **Claude explains bindle in four parts.** Asked what bindle is, Claude gives all four: git-portable, domain-scoped, guarded boundaries, intentional movement. Before, it covered moving context between machines and promotion, but not the read-only locks, leak checks or the domain level. `/bindle` has a "What bindle is" section matching the README's opening (a test keeps them in step), its description triggers on "what is bindle" questions, and onboarding uses the same framing.

## 0.36.0 (2026-11-25)

No upgrade needed. Run `/plugin update bindle` (or `bindle update`), restart Claude Code, then `bindle machine <name>` on each machine. For an existing bindle, add this line to its `AGENTS.md` by hand (`upgrade` doesn't touch that file): "Memories sync to every machine: save what's true everywhere, and name the machine (the user `CLAUDE.md` says which one this is) for a fact true on only one."

- **`bindle machine [<name>]`** names this machine. bindle writes `This machine: <name> (<model>, <arch>, <OS>)` into its block in your user `CLAUDE.md`, so every session and subagent knows which machine it's on and can tell whether a synced memory applies there. The name is kept in `~/bindles/registry.json`, never in a bindle; the hardware is detected, and the session check updates the line when it changes. Also an MCP tool (`machine`).
- Onboarding asks for a machine name; the session check asks once when none is set; `doctor` shows it.

## 0.35.0 (2026-11-25)

Run `bindle upgrade` (the managed hook changed), then `/plugin update bindle` (or `bindle update`) and restart Claude Code.

- **Sync pushes craft, never commits it.** For a bindle that takes explicit writes (craft), sync now pushes commits already made there (a promotion, a hand commit), with the usual fetch and secret check: `bindle sync`, `sync --all`, its hook where it's attached, and the session check where it's global. Before, a promotion into craft reached no other machine until pushed by hand. Sync still never commits there.
- **Uncommitted edits in craft are named.** Instead of a bare "pulled", sync says "N uncommitted change(s), not committed by sync; commit them on purpose", in the terminal at session start too.
- `doctor` no longer calls a fresh promotion into craft stranded when sync is on, and promotion's push hint says the next session start pushes it.

## 0.34.0 (2026-11-25)

Run `bindle upgrade` (the managed hook changed), then `/plugin update bindle` (or `bindle update`) and restart Claude Code.

- **Sync commits notes.** With `"sync": true`, a session end now commits and pushes changes under `notes/` along with memories, so a task note or TODO edited on one machine reaches the others without a hand commit. `notes/scratch/` stays ignored and machine-local. A note that looks like it holds a secret is held back like a memory, and the rest still sync. Bindles without sync are unchanged: the session start still reminds you to commit notes.

## 0.33.0 (2026-11-25)

No upgrade needed. Run `/plugin update bindle` (or `bindle update`), then restart Claude Code.

- **Promotion reaches anything in a bindle.** Craft is read-only in every folder, so any change to it now goes through promotion: `--kind file` places any file by its path in the target (`rules.md`, `agents/reviewer.md`, `memory/machines/work-mac.md`), and `--remove` takes an item out (a memory with its index line). Both are leak-checked (removal has nothing to check) and committed like any promotion, for a target on this machine. Bindle's own files (`bindle.json`, `private-terms.txt`, `hooks/`, `outbox/`, dot folders) are refused.
- **Claude reaches for promotion by the target, not only the wording.** `/bindle:promote` and `/bindle` now cover any change to a bindle that's read-only here, including when a bindle's own file says where something goes, so Claude no longer writes into craft directly.

## 0.32.2 (2026-11-25)

No upgrade needed.

- **`"demo": true` in `bindle.json` no longer silences doctor.** It let the retired bindle-demo repo keep its bindle inside the repo's own history; `/bindle:onboard` replaces that demo and keeps its demo bindle as its own repo. A bindle tracked by its enclosing repo is now always reported, since its memories get pushed with that repo.

## 0.32.1 (2026-11-24)

No upgrade needed. Run `/plugin update bindle` (or `bindle update`), then restart Claude Code.

- **The MCP server starts on Windows.** The plugin started it as `bash bin/py …`, but Claude Code starts MCP servers from the Windows PATH, where Git for Windows doesn't put `bash`, so the bindle tools never loaded and `/bindle:onboard` couldn't call them. `.mcp.json` now runs `bin/py` directly; on Windows that finds the new `bin/py.cmd`, which picks a working Python the same way (skipping the Microsoft Store `python3` stub).

## 0.32.0 (2026-11-24)

No upgrade needed.

- **`/bindle:onboard` skill:** walks a new user through first-time setup — creating or cloning a craft bindle, making it global (so its `rules.md` loads in every session), attaching it, and setting up a remote. The session check offers it when no bindles exist on the machine.
- **Skills and commands renamed** to drop the redundant `bindle-` prefix: `/bindle:promote` (was `bindle:bindle-promote`), `/bindle:onboard`, `/bindle:docs`. The `install --cleanup` step covers the old skill links too.

## 0.31.0 (2026-11-24)

No upgrade needed.

- `bindle update` pulls every bindle (fast-forward only) before upgrading it, so `bindle update --push` is the whole routine on each machine. A bindle it can't bring up to date (offline, diverged, or an uncommitted change the pull would overwrite) is left as it was and not upgraded, with the reason; upgrading a stale copy made a commit that competed with the same upgrade from another machine.

## 0.30.0 (2026-11-24)

Run `bindle update` (the hooks changed), then `bindle global <name>` again for each global bindle (`doctor` names them).

- `bindle global` also imports the bindle's memory index (`memory/MEMORY.md`), so its memories are reachable from every session and subagent, not only its rules. A global craft is now a portable `CLAUDE.md`: rules that always load, lessons that load when relevant.
- Where a global bindle is attached read-only, its hook no longer shows its memory index a second time.
- `doctor` flags a global block written by 0.29 (rules only), and counts the index in the 12,000-character warning.

## 0.29.1 (2026-11-24)

No upgrade needed.

- Tests only: two unit tests failed on Windows (a file name with `"`, which Windows doesn't allow, and a lock-rule check that expected the wrong path form). CI is green on every OS again.

## 0.29.0 (2026-11-24)

Run `bindle update` (the rules hook changed, so every bindle needs an upgrade).

- `bindle global <name>` makes a bindle's `rules.md` load in every session, every subagent and every folder: it adds an import of it to a marked block in your user `CLAUDE.md` (`~/.claude/CLAUDE.md`, or in `$CLAUDE_CONFIG_DIR`). The rest of that file is untouched, in its own encoding and line endings; running it twice changes nothing. `--off` removes it. Also an MCP tool (`global`).
- Where a global bindle is also attached, its hook no longer shows `rules.md`, so the rules don't load twice.
- The session check pulls each global bindle that has sync on (pull only) and says in the terminal when a pull fails or a global bindle is behind its remote. Its hook timeout is now 30 seconds, to leave room for those pulls.
- `doctor` lists global bindles and flags an import whose bindle moved or was renamed, a global `rules.md` over 12,000 characters, and a global bindle behind its remote. The 9,000-character limit for attached rules no longer applies to a global bindle.

## 0.28.0 (2026-11-24)

Run `bindle upgrade` (the session hook's wording changed).

- Memory organization is Claude's call: the session hook, the bindle template's `AGENTS.md`, the README and the design describe the `projects/<project>/` layout as a default, not a rule.
- Memories no longer need a `boundary:` tag. `/bindle-promote` picks candidates by content, and promoted memories keep Claude Code's own frontmatter.
- Existing bindles keep their copied `AGENTS.md`; edit its `memory/` line to match if you like.

## 0.27.2 (2026-11-24)

No upgrade needed.

- Install: the README now includes `/plugin install bindle@bindle --scope user`; adding the marketplace alone doesn't install the plugin.
- `bindle install --cleanup` removes the old `/bindle` and `/bindle-promote` links even though their target (`global/`) is gone.
- `doctor` warns when bindle's own plugin isn't enabled, and when old-install links remain.

## 0.27.1 (2026-11-23)

No upgrade needed.

- `bindle update` says whether bindle itself changed first, not after the upgrade output.

## 0.27.0 (2026-11-23)

No upgrade needed. From now on, `bindle update` does the whole update.

- `bindle update [--push]`: pulls bindle itself, refreshes `/bindle` and `/bindle-promote`, and upgrades every bindle; `--push` also pushes each bindle it upgraded. The session check and `doctor` now point to it.

## 0.26.0 (2026-11-23)

Run `bindle upgrade` (the hook changed), then push each bindle. On Windows, `bindle install` again (`/bindle` and the promotion skill changed). Fixes from a whole-repo adversarial review.

- Sync commits and pushes `projects/` (project memories) too, and secret-checks it. Before every push it checks exactly what the push would send that the remote doesn't already have (binary files, odd names and diff settings included), so a secret committed by hand is never pushed, even if a later commit removed it; `doctor` says how to take it out.
- A file that looks like a secret is held back and the rest still sync; the session start says so in the terminal.
- A bindle that's read-only in a folder is pulled (fast-forward only) and never pushed.
- Sync fetches before it pushes: a remote whose history was rewritten (to remove a leaked secret, say) never gets the removed commits back from another machine, in that session or any later one, and the secret check compares against what the remote really has. It rebases only when the remote moved, stashing uncommitted work only when the remote didn't change the same files (no conflict markers in your notes), and pushes only the checked branch. Sync problems show at the next session start and in `doctor` (every problem of the latest run), with unresolved conflicts and a leftover autostash. Being offline isn't flagged, but a rejected key or a missing remote is, and so are commits that haven't reached the remote for a day. Problems from a session's end, including code a rebase brought in, show at the next session start.
- An edited `MEMORY.md` no longer stops sync (a status-parsing bug this release would otherwise have made worse).
- Network calls give up after a few seconds on a stalled network and end git's helper processes too, and respect a repo's own `core.sshCommand` and `GIT_SSH`. `bindle sync` pushes before it pulls, like the hooks.
- The code-change warning's review command covers every commit the pull brought.
- `upgrade` never goes backwards: `bindle.json` records the bindle version that wrote a bindle's files, and an older copy says to pull bindle instead (`upgrade --all` skips it, upgrades the rest and exits with an error). It also leaves deleted template files deleted.
- `collect` shows each item's content (`--dry-run` shows it and moves nothing), takes allowed terms only from its own `--allow` (an item's record isn't trusted), and rejects multi-line descriptions. Promote and collect always print the push command, and `doctor` warns about unpushed commits in a bindle no session pushes.
- The read-only lock also covers a bindle's path through a linked `~/bindles`.
- Claude recognizes plain requests to put something in another bindle ("add this to my personal bindle too", "move this skill to my craft") as promotions: the promote skill, `/bindle` and the writable bindle's session-start text name them.
- Docs: the README quick start pushes `HEAD` (works where git's default branch is `master`); MIGRATION.md no longer attaches personal in work folders.

## 0.25.0 (2026-11-23)

No upgrade needed. On Windows, `bindle install` again (`/bindle` changed).

- The session check also says when bindle has a new release to pull, or a bindle needs `bindle upgrade`. New tags are fetched in the background at most once a day; `BINDLE_UPDATE_CHECK=off` turns that off.

## 0.24.0 (2026-11-23)

Run `bindle upgrade` (the hook changed).

- When a sync pulls changes to a bindle's code (hooks, servers, `bin/`), the session start says so in the terminal, not only to Claude.

## 0.23.0 (2026-11-22)

No upgrade needed. On Windows, `bindle install` again (`/bindle` and the promotion skill changed).

- `bindle list` says "not attached here" instead of "not on here", which read as "not on this machine" and sent a note for a bindle on this machine to the outbox.

## 0.22.0 (2026-11-22)

Run `bindle upgrade` (the hook changed). On Windows, `bindle install` again (`/bindle` and the promotion skill changed).

- A session start with notes waiting in the inbox says so in the terminal, not only to Claude.
- `/bindle`, the promotion skill and MIGRATION.md ask choices (yes or no, which bindle, approve or edit or drop) as a select.

## 0.21.3 (2026-11-22)

No upgrade needed. On Windows, `bindle install` again (the promotion skill changed).

- `/bindle-promote`: approving a draft is a select (Approve, Edit, Drop) with the draft as its preview, instead of a typed answer.

## 0.21.2 (2026-11-22)

No upgrade needed. On Windows, `bindle install` again (`/bindle` changed).

- `/bindle`: setting up a new domain attaches with `--repos`, suggests the session check, and offers to migrate old memories.

## 0.21.1 (2026-11-22)

No upgrade needed. On Windows, `bindle install` again (`/bindle` changed).

- `/bindle`: when asked to make a bindle, Claude always passes `--at`, asking whether it's a domain bindle (`<domain folder>/.bindle`) or one for many folders (`~/bindles/<name>`), instead of relying on the `./.bindle` default.

## 0.21.0 (2026-11-22)

No upgrade needed. On Windows, `bindle install` again (`/bindle` changed).

- Every command that takes a bindle accepts its name or its path: `promote`'s source, `collect`, the `outbox` commands and `upgrade` took only a path before (found writing the demo walkthrough).
- `doctor`'s suggested commands, and the hint after `outbox add`, name the bindle when its name finds it, instead of printing its path.

## 0.20.1 (2026-11-22)

No upgrade needed. On Windows, `bindle install` again (`/bindle` changed).

- `/bindle` now tells Claude about `--allow` (letting a private term through a promotion once you've approved it) and that `outbox add` takes notes too; the README lists `outbox add --allow` and the session check's `--hook`.
- Tests catch documentation drift: every command option must appear in the README and `/bindle`, every `bindle …` example in a code block must parse, AGENTS.md must name every module and script (and only paths that exist), and the newest changelog entry must be the current version.

## 0.20.0 (2026-11-22)

No upgrade needed. Recommended: `bindle install --session-check`, then `bindle attach <bindle> <folder> --writable` again in each folder with a writable bindle, so the check knows it (`bindle doctor` reminds you).

- The session check (opt-in): `bindle install --session-check` adds one SessionStart hook to `~/.claude/settings.json` that warns when a session starts inside a folder attached writable, in a folder (usually a repo) with no writable bindle of its own, and gives the attach command. Silent everywhere else. `--no-session-check` removes it.
- `bindle session-check [<folder>]` shows what it would say.
- The registry records folders attached writable (`domains`); `detach` removes them.

## 0.19.0 (2026-11-22)

No upgrade needed.

- `bindle doctor` warns, in a folder with a writable bindle, about each repo directly inside it whose sessions wouldn't load that bindle or save memories to it, and gives the attach command. Repos that write to another bindle on purpose are left alone.

## 0.18.0 (2026-11-22)

No upgrade needed.

- `bindle attach --repos` and `bindle detach --repos`: act on a domain folder and every git repo directly inside it, since a session started in a repo reads only that repo's settings. Other bindles inside the folder are skipped. A writable conflict or an unreadable settings file in any of them changes none; `detach --repos` also clears a bindle that moved from every repo.

## 0.17.1 (2026-11-22)

**Run `bindle upgrade --all`** (adds a line to each bindle's `.gitignore`); for a bindle that's read-only where you are, run it yourself.

- Every bindle ignores `.claude/settings.local.json`, so attaching another bindle to a bindle's own folder (for example a work bindle read-only in craft's folder, to draw on real patterns while writing general skills) never commits that bindle's paths and name. Before, this relied on a global gitignore.
- README: attaching a domain bindle read-only to craft's folder.

## 0.17.0 (2026-11-22)

No upgrade needed. On Windows, `bindle install` again (the promotion skill changed).

- A private term in a draft is now a confirmation, not a wall: `--allow <term>` (on `promote` and `outbox add`, honored by `collect`) lets through a term you've decided is fine. Possible secrets stay a hard stop.
- `/bindle-promote`: offers to remove the original when you're moving rather than copying; says to remove things from another bindle in that bindle's own folder; explains that rules move by hand; covers customizing a craft skill for a domain (craft as the source).

## 0.16.0 (2026-11-22)

No upgrade needed. On Windows, `bindle install` again (the promotion skill changed).

- `bindle promote --replace` updates a memory, skill or command already in the target, such as improving a craft skill from a session in another domain. It's checked like any promotion; without the flag nothing is overwritten. A replaced skill folder loses files the new version dropped.
- `bindle promote --dry-run` prints what would change, as a diff when replacing, so you approve the exact change.

## 0.15.0 (2026-11-22)

**Run `bindle upgrade --all`** (changed `hooks/bindle_hook.py`); for a bindle that's read-only where you are, run it yourself. On Windows, also `bindle install`.

- A `note` promotion kind: a reminder or todo for another domain ("remind me in globex to send the invoice"), checked like any promotion and appended to the target's `notes/inbox.md` with the date and where it came from.
- Session start in a writable bindle mentions notes waiting in its inbox.

## 0.14.0 (2026-11-22)

No upgrade needed. Run `bindle install` again on Windows (the promotion skill changed).

- Promotion is one step: `bindle promote <source> <draft> --into <target>` checks an approved draft (private terms, secrets, nothing overwritten) and places it in the target, which can be named. The original stays; a second target is a second promotion.
- The outbox is now only for targets on another machine: `outbox add` there, then `bindle collect` where the target lives, which delivers the item and removes it from the outbox. `bindle outbox list --all` shows what's waiting anywhere. `outbox clean` removes items an older version left marked "collected".
- `/bindle-promote` rewritten around asking in plain words ("promote the doc-style skill to my craft"): it finds the item and the target, drafts a general version, checks with you, promotes, and offers to push the target.

## 0.13.0 (2026-11-22)

No upgrade needed.

- `bindle sync --all` pulls every bindle `bindle list` finds, and commits and pushes `memory/` and `outbox/` in those that can be writable (the same secret check applies).

## 0.12.0 (2026-11-22)

No upgrade needed.

- `bindle upgrade --all` upgrades every bindle `bindle list` finds (in `~/bindles` and its registry), so a bindle release is one command on each machine.

## 0.11.0 (2026-11-22)

No upgrade needed. Bindles attached before this version join the registry the next time you attach them (`bindle attach <path> <folder>` again is safe).

- A registry, `~/bindles/registry.json`: where bindles outside `~/bindles` live, by name. `new` and `attach` keep it current, so a domain bindle can be named from any folder (`bindle attach acme`, `bindle list`). Duplicate names are warned about, since Claude Code's marketplace names are machine-wide.
- `bindle list` includes registered bindles, and registered ones whose folder is gone.
- `bindle` with no arguments prints every command.

## 0.10.0 (2026-11-22)

No upgrade needed.

- `bindle list [<folder>]` lists your bindles: those in `$BINDLE_HOME` (default `~/bindles`) plus those attached to the folder, each with its audience, writes and whether it's writable there.
- `bindle outbox remove <bindle> --items …` drops named outbox items whatever their status, for an approval you changed your mind about.
- `/bindle-promote` asks which bindle to collect into, offering what `bindle list` shows; it never chooses.

## 0.9.0 (2026-11-22)

No upgrade needed.

- `doctor` flags a bindle whose three names (bindle.json, plugin.json, marketplace.json) disagree, as after a half-done rename.
- `bindle outbox clean <bindle>` removes outbox items already collected, and commits the removal; items not yet collected stay.
- README: "Renaming a bindle" (manual steps; there's no rename command).

## 0.8.1 (2026-11-22)

No upgrade needed.

- Fix: attaching a bindle that moved after it was detached failed ("Plugin not found in marketplace"), because detach keeps the folder's marketplace entry at the old path. `attach` now re-points it.

## 0.8.0 (2026-11-22)

No upgrade needed. Run `bindle install` again only if you installed by copying (Windows); links pick up the new `/bindle` on their own.

- `bindle terms <bindle>` suggests private terms from the domain folder: its name, its repos' names, their remotes' owners and names, and ticket prefixes seen in recent commits. It never writes the file; you pick.
- `doctor` warns when the writable bindle's `private-terms.txt` is empty, since promotion's leak check then passes everything.
- `/bindle` rewritten so Claude in any session understands the model and handles requests like "attach craft here" or "make acme writable".
- MIGRATION.md and `/bindle-promote` use `bindle terms` when a bindle has no terms. AGENTS.md: docs ship with every change, and tests check that README and `/bindle` list every command.

## 0.7.0 (2026-11-22)

No upgrade needed.

- `bindle attach craft` finds a bindle by name in `~/bindles/`, or in `$BINDLE_HOME` if set. A path that exists still means that path.
- README: MCP server commands must exist under the same name on every machine (`python3` opens the Microsoft Store on Windows).

## 0.6.1 (2026-11-21)

**Run `bindle upgrade`** (changed `hooks/bindle_hook.py`); for a bindle that's read-only where it's attached, run it yourself.

- Session start in the writable bindle commits and pushes memories a previous session left uncommitted. Closing the Claude app can skip SessionEnd (seen on Windows), so this no longer leaves memories behind.
- README: troubleshooting for two GitHub accounts on one machine.

## 0.6.0 (2026-11-21)

**Run `bindle upgrade`** (new managed `hooks/run`, changed `hooks/hooks.json`, `.gitattributes` gains an LF rule); for a bindle that's read-only where it's attached, run it yourself. Windows support.

- Windows: hooks run through `hooks/run`, which finds a working Python 3.9+ (`python3`, `python` or `py`; on Windows `python3` is often a Store stub). Lock rules use Claude Code's POSIX path form (`C:\\x` becomes `//c/x`). `install` falls back to copying where symlinks aren't allowed and writes a `bindle.cmd` launcher. `attach` accepts a folder inside a repo on Windows, where Claude Code reads settings in the launch folder. `doctor` quotes paths for PowerShell and cmd.
- bindle always writes UTF-8 with LF line endings, and `.gitattributes` keeps a bindle's text files LF on every OS (CRLF made git misread a bindle's `.gitignore` on Windows, and breaks shell scripts).
- Git output is read as UTF-8 on every OS.
- CI runs on Windows too.

## 0.5.1 (2026-11-21)

**Run `bindle upgrade`** (changed `hooks/bindle_hook.py`); for a bindle that's read-only where it's attached, run it yourself.

- Trust warnings (warnings, not refusals): `attach` and `doctor` list what a read-only bindle runs on the machine beyond bindle's own hooks (extra hook files, hooks or servers declared in `plugin.json`, `.mcp.json`, `.lsp.json`, `bin/`). `doctor` has a Warnings section that doesn't fail the check.
- When a session-start pull changes any of those files, the session is told right away, before they run in the next session.

## 0.5.0 (2026-11-21)

**Run `bindle upgrade`** (the hooks are now one Python file; the bash scripts are removed); for a bindle that's read-only where it's attached, run it yourself. Hardening from an independent review.

- **One implementation:** `hooks/bindle_hook.py` runs the hooks and is imported by the CLI, so the writable check, sync and the secret check can't disagree. Settings are parsed as JSON, and paths are compared properly (accents, brackets and spaces in paths work).
- **The CLI is a package** (`bindle/`), with `bin/bindle` as its entry point.
- **Promotion hardened:** `outbox add` records a hash of the approved content; `collect` refuses an item that isn't approved, changed since approval, points outside its folder, or contains symlinks. The leak check now covers the item's name, description and file names, not just contents. `collect` checks every destination before writing, so a failure leaves both bindles untouched, and it reports commits that failed.
- **Wider secret check:** case-insensitive, matches keywords inside longer names (`AWS_SECRET_ACCESS_KEY`), more token formats (`github_pat_`, `AIza…`, `sk-ant-`, `xapp-`), ignores placeholders like `${VAR}`, and handles file names with non-ASCII characters.
- **Fixes:** `doctor` flags a remote with no upstream (sync was silently keeping commits local); memories sync when `outbox/` is missing; the sync log works in worktrees; sync skips while a merge or rebase is in progress; `upgrade` stamps a missing layout instead of crashing; `detach` matches attached names before paths and can remove a bindle that moved; `doctor`'s fix commands quote paths; `doctor` warns when a read-only bindle's memory index is too long to show.

## 0.4.6 (2026-11-21)

**Run `bindle upgrade`** (adds `.gitattributes`); for a bindle that's read-only where it's attached, run it yourself.

- Fix: two machines adding memories between syncs both append to `MEMORY.md`, which stopped the rebase and left one machine's memory unpushed. `.gitattributes` now merges `memory/MEMORY.md` and `projects/*/index.md` with git's union driver, keeping both sides' lines.
- `bindle upgrade` appends missing template lines to `.gitattributes` as well as `.gitignore`.

## 0.4.5 (2026-11-21)

- `doctor` ends with a copy-and-paste command for each bindle that needs upgrading (`bindle upgrade <path>`, plus `&& git -C <path> push` when it has a remote), noting that in Claude Code it's prefixed with `!` because a read-only bindle is locked to Claude.

## 0.4.4 (2026-11-21)

**Run `bindle upgrade`** (changed `hooks/session-start.sh`; adds `notes/scratch/` and its ignore rules); for a bindle that's read-only where it's attached, run it yourself.

- `notes/scratch/`: machine-local notes, ignored by git (its README is kept), never carried to other machines.
- Secrets in notes: `doctor` checks committable notes (and memory and outbox) for credentials and suggests moving them to secure storage with a pointer; the session start flags an uncommitted note that looks like it holds one. Files git ignores aren't checked.
- `bindle upgrade` appends template ignore rules a bindle's `.gitignore` lacks, never rewriting its own rules.

## 0.4.3 (2026-11-21)

**Run `bindle upgrade`** (changed `hooks/session-start.sh`); for a bindle that's read-only where it's attached, run it yourself.

- Where a bindle is writable, the session start mentions uncommitted changes (and how many are in notes), so the session can remind the person to commit. With sync on, `memory/` and `outbox/` aren't counted, since sync commits them. Sync works without a remote too: it commits locally and skips the push.

## 0.4.2 (2026-11-21)

**Run `bindle upgrade`** (changed `hooks/rules.sh`). A read-only bindle is locked in folders where it's attached, so upgrade it yourself or from a folder where it isn't attached.

- A bindle's rules arrive framed as standing instructions to follow like CLAUDE.md, not as plain hook output.

## 0.4.1 (2026-11-21)

**Run `bindle upgrade`** (changed `hooks/session-start.sh`).

- Where a bindle is writable, the session is told where its notes are (and to start at `notes/README.md` if there is one). Notes still aren't loaded automatically.
- MIGRATION.md: move an existing notes folder into the bindle and leave a symlink at the old path.

## 0.4.0 (2026-11-21)

**Run `bindle install` again** (it now links the `/bindle-promote` skill) and **`bindle upgrade`** (sync includes `outbox/`; new template files `private-terms.txt` and `outbox/`).

- Promotion through an outbox: `/bindle-promote` drafts general rewrites in the source domain's session; `bindle outbox add` stores an approved draft after a leak check (the source's `private-terms.txt`, whole words; a term ending in punctuation, like a ticket prefix `ACME-`, matches what follows) and the secret check; `bindle collect <source> --into <target> --items …` rechecks, copies memories (with an index line), skills or commands into the target, marks them collected, and commits both bindles. Naming the items puts them in Claude Code's permission prompt.
- Bindles have an `audience` (private, shared, public) and `writes` (implicit, explicit): `bindle new --audience shared --writes explicit` makes a craft bindle; `attach --writable` refuses an explicit bindle.
- `outbox/` syncs along with `memory/`, so items prepared on one machine can be collected on another.

## 0.3.2 (2026-11-21)

**Run `bindle upgrade`** (changed `hooks/session-start.sh`).

- A memory goes at the lowest level that covers everything it's about: only one project → `projects/<project>/`; spanning projects (how two repos interact, domain-wide conventions) → `memory/`.

## 0.3.1 (2026-11-21)

**Run `bindle upgrade`** (changed `hooks/session-start.sh`).

- The writable bindle's session-start line tells the session to file a memory about one project in `projects/<project>/` (listed in that folder's `index.md`), with one pointer line per project in `MEMORY.md`, so the always-loaded index stays short.

## 0.3.0 (2026-11-21)

**Run `bindle upgrade`** (new managed hook `rules.sh`, changed `hooks.json`), then **re-run `bindle attach`** for each read-only bindle so it gets locked (`bindle doctor` lists them).

- Rules load: each bindle's `rules.md` reaches every session where the bindle is on, through its own SessionStart hook (no CLAUDE.md edits, no import prompts). `doctor` warns when `rules.md` nears the hook's 10,000-character cap.
- Read-only bindles are locked: `attach` adds an `Edit(//<bindle>/**)` deny rule for a bindle that isn't writable in that folder, so a session can't edit it; `detach` and `attach --writable` remove it. `doctor` flags a read-only bindle that isn't locked, and a writable one that is.

## 0.2.0 (2026-11-21)

A rebuild around one model: every bindle has the same shape, folders turn bindles on, and one is writable. **Bindles from 0.1.0 aren't compatible; create new ones and migrate (MIGRATION.md).**

- CLI rewritten in Python: `install`, `new`, `attach`, `detach`, `doctor`, `sync`, `upgrade`, `--version`.
- A bindle is a Claude Code plugin with `bindle.json`, `memory/`, `notes/`, `rules.md`, `projects/` and managed hooks.
- Memory sync through each bindle's hooks (opt-in, `"sync": true`): pull at session start, commit `memory/` and push at session end; a memory that looks like a secret is never committed.
- `bindle new` inside a git repo excludes the bindle there; `doctor` flags a bindle a repo would commit.
- `AGENTS.md` in the base and in every bindle; each bindle tells the session whether it's writable or read-only.

## 0.1.0 (2026-07)

The first attempt: layers installed by a symlink farm, memory copied into place, `init-layer` and `init-project`. Replaced by 0.2.0.
