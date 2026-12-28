---
name: onboard
description: Set up bindle for the first time — create or clone bindles, attach them, and see them work. Offered by the session check when no bindles exist.
---

# Onboard

Walk the person through their first bindle setup. They should never need to type a bindle command — you call the MCP tools.

If they ask what bindle is, give the four parts from `/bindle` ("What bindle is"): git-portable, domain-scoped, guarded boundaries, intentional movement. The global toolkit and the demo domain below show the first two; read-only bindles and promotion show the other two.

**Ask choices as a select.** When the person picks from a few options (yes or no, which bindle, which kind, which path, approve or edit or drop), ask with the AskUserQuestion tool so they can arrow through them: recommended option first, and the question names the item, since the dialog can hide what you wrote before it. Answers they have to type (a path, a name, private terms, a remote URL) stay plain questions, as does everything when that tool isn't available.

## 1. Already have bindles?

Ask first: "Do you already have bindles on another machine, or is this a fresh start?"

- **Clone flow:** for each bindle they name, get its git URL and ask which kind it is (Options: **Toolkit**: global rules and skills that follow them everywhere; **Domain**: one context kept to its own folder, such as a job, a client, or their personal projects). Clone it to where that kind lives (`~/bindles/<name>` for a toolkit; `<domain folder>/.bindle` for a domain, asking which folder):
  ```
  git clone <url> <destination>
  ```
  Then attach it by kind:
  - **This machine:** call `machine` with no name (it gives a suggestion when the hostname offers one), ask them for a short name, and call `machine` with it, so sessions know which machine they're on.
  - **Toolkit:** call `global` so its rules load everywhere, and `attach` it read-only to the folders they work in. Read its `bindle.json` first: one with `"writes": "explicit"` only takes promoted material and can't be writable anywhere.
  - **Domain:** `attach` it writable to the domain folder with repos=true, since a session started in a repo inside the folder reads only that repo's settings.

  Call `doctor` at the end. Done — skip to step 6 (remotes are already set by the clone).

- **Fresh start:** continue to step 2.

## 2. Create a toolkit — your portable rules

Explain what this bindle is in terms of what it does for them, not the mechanics:

> "This creates a place for instructions that follow you everywhere — your preferences for how Claude works, your workflow rules, skills you build up over time. Think of it as a portable CLAUDE.md that loads in every session, every subagent, in any folder, on any machine where you clone it."

1. Ask what to call it: a select with **craft** first (a common name for it), and Other for their own. The name is the prefix of its skills (`/<name>:…`), so suggest something short without "bindle" in it. Below, `<toolkit>` means the name they chose.
2. Call the `new` tool: name=`<toolkit>`, at=`~/bindles/<toolkit>`, sync=false (no remote yet).
3. Call `global` with bindle=`<toolkit>` — this imports its `rules.md` and memory index into the user `CLAUDE.md` and installs its plugin at user scope, so its rules, agents and skills load everywhere.
4. Name this machine: call `machine` with no name, ask them for a short name (a select with its suggestion first when it gives one; otherwise a plain question with examples such as work-laptop), then call `machine` with it. Say why in one line: memories reach every machine, and the name lets Claude tell whether one applies here.

Tell them: "Created your <toolkit> bindle and set it global. Let's put something in it so you can see it working."

## 3. Write your first rule

Make the loop tangible right now — don't just say "you'll see it next session."

1. Ask: "What's one instruction you'd want Claude to follow in every session? Something like 'prefer concise responses' or 'always use TypeScript' — or I can add a starter for you." (Options: **I'll pick one**, **Add a starter for me**, **Skip**)

2. If they pick one or want a starter: write it into `rules.md` in the <toolkit> bindle. For a starter, use something lightweight and useful:
   ```
   Keep responses concise. Lead with the answer, then explain if needed.
   ```

3. Tell them: "That rule is now in <toolkit>'s rules.md. Because <toolkit> is global, it'll load in every session from now on — this folder, other folders, subagents, everywhere. You can edit it any time."

This is the moment they understand what a global bindle does. Make it concrete.

4. Then suggest explicit writes, and leave it their call: "If you plan to load this everywhere in place of your CLAUDE.md, you may want to turn on explicit writes. Then nothing is saved into it automatically, and things arrive only when you promote them, so you stay intentional about what loads globally. The trade-off: changes, even a new rule, go through `/bindle:promote` instead of a direct edit." (Options: **Not now**, **Turn on explicit writes**.) Default to **Not now**; it's easier to start with. If they turn it on: set `"writes": "explicit"` in its `bindle.json`, commit it (`git -C ~/bindles/<toolkit> commit -am "Explicit writes"`), and call `global` with bindle=`<toolkit>` again, which locks it against edit tools from the next session.

## 4. Create a demo domain — context isolation

This is the other half of what bindle does: a domain bindle keeps its context — memories, notes, private terms — isolated to where it belongs. The toolkit's rules still apply (they're global), but the domain's own context stays separate.

Explain the contrast:

> "<toolkit> follows you everywhere. But when you work for a company or a client, that context — their systems, their data, your notes about their codebase — should stay in its own place, not leak into personal projects or other clients. A domain bindle is that place."

1. Create a demo domain folder: `mkdir -p ~/onboard-demo` (or use the current folder if it's a reasonable project folder — ask).
2. Call the `new` tool: name=`demo`, at=`~/onboard-demo/.bindle`, sync=false.
3. Call `attach` with bindle=`demo`, folder=`~/onboard-demo`, writable=true. Also attach the toolkit there read-only: call `attach` with bindle=`<toolkit>`, folder=`~/onboard-demo`.

Tell them: "Now ~/onboard-demo has its own domain bindle. Memories saved there stay in the demo bindle — they won't show up in <toolkit> or anywhere else. But <toolkit>'s rules still load, because they're global."

Point out what this means in practice:
- "In a session in ~/onboard-demo: <toolkit>'s rules apply, but memories go to the demo bindle."
- "In a session anywhere else: <toolkit>'s rules apply, but the demo bindle's context doesn't load."
- "If the demo bindle had private terms (company names, internal systems), promotion would catch them before anything leaves."

Don't say bindle hides Claude Code's default memories: Claude Code already keeps those per project folder. What bindle adds is that a domain's memories load in every folder and repo of that domain, on every machine, and nowhere else.

**Check the global layer.** Read the user `CLAUDE.md` (`$CLAUDE_CONFIG_DIR/CLAUDE.md` when that's set, else `~/.claude/CLAUDE.md`). If it has anything outside bindle's marked block (`<!-- bindle global: start … -->` to `<!-- bindle global: end -->`), say so plainly, or they'll see it load in the demo and think isolation is broken:

> "Your `~/.claude/CLAUDE.md` has your own instructions in it, outside the part bindle manages. That file is Claude Code's global layer: it loads in every session, the demo folder included. Moving its domain-specific parts into bindles (the migration step, next) is what completes the separation."

**Show it, in 30 seconds.** Attachments take effect from the next session, so offer a check they can run once this setup is done:

> "Start a new session in ~/onboard-demo and say 'remember the demo password is banana'. Then start a session anywhere else and ask what the demo password is: Claude won't know. Back in ~/onboard-demo, it will."

Then: "This demo folder is yours to delete any time — it's just to show how the pieces fit. When you start a real project or job, `bindle new` creates the real one."

## 5. Migration — finish the separation

Frame this as the last part of isolation: the demo shows the shape, and migration moves what they already have (their own `CLAUDE.md` lines, existing memories) to where it belongs, so each domain's context loads only in that domain.

Check quickly whether they have existing Claude Code memories, or a user `CLAUDE.md` with content outside bindle's block. Look for `~/.claude/memory/` or the default memory folder for the current project directory.

- If either exists, mention it briefly: "I see some existing Claude Code memories (or your own `CLAUDE.md`). Want to bring them into bindles, so each domain's part loads only in that domain? I'll show you what's there and you pick what to keep." (Options: **Yes, let's look**, **Skip for now**)
- If yes: follow MIGRATION.md in the bindle repo. Inventory, show them, go step by step with approval.
- If skip or nothing found: move on without ceremony.

## 6. Remotes

For each bindle created (not cloned):

Ask: "Want to back up <toolkit> to a git remote so it syncs across machines? (A private repo on GitHub, GitLab, etc.)" (Options: **Yes — I'll set one up**, **Not now**)

- If yes: tell them to create a private repo, then give the commands. Bindle never adds a remote itself — give the commands and let them run them:
  ```
  git -C ~/bindles/<toolkit> remote add origin <their-url>
  git -C ~/bindles/<toolkit> push -u origin HEAD
  ```
  Once the remote is set, offer to enable sync (update `bindle.json` to set `"sync": true`) so memories auto-push.
- If not now: "No problem — you can add a remote any time. On another machine, clone it into place and attach it."

Don't ask about a remote for the demo bindle — it's disposable.

## 7. Wrap up

Call `doctor` to show the final state. Then give them something concrete to try — settings take effect next session, so this is how they see it all working:

> "Everything's set up. Here's how to see both pieces in action:
>
> 1. Start a new session in ~/onboard-demo — you'll see <toolkit>'s rules load (they're global) and the demo bindle receiving memories.
> 2. Say 'remember the demo password is banana' — it goes into the demo bindle.
> 3. Start a session somewhere else and ask for the demo password — <toolkit>'s rules still load, but Claude won't know it. That's context isolation: the demo's context stays in its domain.
>
> The demo folder is safe to delete when you're done. To create a real domain bindle for a job or client: `bindle new`."

End with: "As you work, lessons worth keeping across projects go into <toolkit> with `/bindle:promote`. It becomes your toolkit; domain bindles keep each context in its own place."

Link to the docs: "For the full picture — how promotion works, private terms, syncing across machines, migration — type `/bindle:docs`."
