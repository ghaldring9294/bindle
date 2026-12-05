# bindle

[![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-support-yellow?logo=buymeacoffee)](https://buymeacoffee.com/ghaldring9294)

**Context for a whole domain, not just one repo.** Claude Code's context is either per repo or global. bindle adds the layer in between: one employer's or client's rules, skills and memories, shared across all its repos and loaded nowhere else. Your context syncs across machines through git, and when a lesson is worth taking with you, promotion rewrites it into a general form you approve.

It fills three gaps:

- **Across repos.** A `CLAUDE.md` covers one repo; `~/.claude/CLAUDE.md` covers everything. Nothing covers "everything about this client, in all its repos, and nowhere else." A domain bindle does.
- **Across machines.** Claude Code's memory stays on the machine that wrote it. With bindle, save a memory on your laptop, close the session, open one on your desktop, and it's there.
- **Across domains.** A lesson moves from one domain to another only as a rewrite you approve, checked for private names and secrets. That's what makes the boundaries worth trusting.

Many people already carry their context in git, as one `CLAUDE.md` that loads everywhere. bindle is that, with boundaries: dotfiles for Claude Code, but scoped. Its guardrails are there to keep you intentional, not to get in your way; the only hard stop is a secret.

[Full documentation](docs/reference.md) · [Install](#install) · [Getting started](#getting-started) · [How it works](#how-it-works) · [Coming from a single CLAUDE.md](#coming-from-a-single-claudemd) · [Scenarios](#scenarios)

<!-- TODO: demo GIF or short clip: make a domain bindle, save a memory, open it on another machine. -->

You use bindle by asking Claude in plain language:

> "Make a bindle for ~/acme and attach it to every repo in there."
> "Remember that acme's staging deploys need a VPN."
> "Promote this lesson to craft."

## Install

You need Claude Code 2.1.74 or later, git, and Python 3.9 or later, on macOS, Linux or Windows ([Windows notes](docs/reference.md#installing)). In Claude Code, run:

```
/plugin marketplace add https://github.com/ghaldring9294/bindle.git
/plugin install bindle@bindle --scope user
```

That's all; next, [get started](#getting-started). For installing from a clone, what the plugin adds and the update check, see [Installing](docs/reference.md#installing).

**If an update fails** (for example after bindle's history on GitHub was rewritten), reinstall the plugin; your bindles aren't touched:
```
/plugin marketplace remove bindle
/plugin marketplace add https://github.com/ghaldring9294/bindle.git
/plugin install bindle@bindle --scope user
```
Installed from a clone? `bindle update` follows a rewritten history by itself when you have no commits of your own there. If it says the clone has commits the remote doesn't, and you don't need them: `git -C <clone> fetch`, then `git -C <clone> reset --hard @{upstream}`.

## Getting started

Start Claude Code in any folder. With no bindles yet, the session's first lines offer `/bindle:onboard`, which walks you through setup: a **global** bindle for the rules and skills you want in every session (it calls it `craft`, the name these docs use in examples), your first rule, a demo of how a domain bindle keeps one context to its own folder, and a remote so it all travels between machines. If you already have bindles on another machine, it clones them instead. You don't type any `bindle` commands; Claude runs them.

After that, ask Claude in your own words:

| Ask | What happens |
|---|---|
| "attach craft here" | craft turns on for this folder, read-only |
| "make acme writable here" | new memories from this folder go to acme |
| "attach acme to every repo in ~/acme" | the folder and each repo directly inside it, so acme is on wherever you start Claude there |
| "make craft's rules apply everywhere" | craft's rules load in every session, subagent and folder |
| "what's on here?" | Claude checks the folder and summarizes what's on and anything wrong |
| "make a bindle for ~/acme" | a new domain bindle, with its private terms, writable in that folder |
| "promote this lesson to craft" | Claude drafts a general version; it moves only once you approve |
| "remind me in globex to send the invoice" | a note waits for the next session in globex's folder |
| "update bindle" | pulls and upgrades every bindle |

The multi-repo case is one command, since Claude Code treats each git repo as its own starting point:
```
bindle attach acme ~/acme --writable --repos
```

Changes to what's attached take effect in your next session, since Claude Code reads settings when a session starts. `/bindle` teaches Claude bindle in any session, and `/bindle:docs` links to these docs.

## How it works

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

A typical setup at work, launching Claude Code from `~/acme`:

```mermaid
flowchart LR
    F["~/acme<br/>(the folder you launch Claude from)"]
    A["acme bindle<br/>~/acme/.bindle"]
    C["craft bindle (global)<br/>your professional toolkit"]
    F -- "on, writable:<br/>new memories go here" --> A
    F -- "on, read-only:<br/>skills and rules only" --> C
```

Any other domain's bindle isn't attached at `~/acme`, so nothing from it loads there; in that domain's own folder, its bindle is the writable one instead. More in [Everyday use](docs/reference.md#everyday-use) and [the design](docs/design.md).

## Coming from a single CLAUDE.md

If your context today is one `CLAUDE.md` and a memory folder per project, ask Claude to "move my setup into bindles". It follows [MIGRATION.md](MIGRATION.md): it inventories what you have, proposes which bindle each piece belongs in, and moves nothing until you approve. Nothing is deleted. The general part of your `CLAUDE.md` becomes a global bindle; each employer's or client's part becomes that domain's bindle.

Then use promotion to clean up as you go. When a domain lesson turns out to be general ("small PRs review faster"), promote it to your global bindle; when a global rule turns out to be one client's habit, move it into that client's bindle. Over time the global bindle holds only what's worth loading everywhere.

## Scenarios

Made-up names; replace the paths with your own. Each gives what you'd ask Claude, then the commands it runs, in case you'd rather run them yourself (see [Using the terminal](docs/reference.md#using-the-terminal)).

**An employee.** Your employer's bindle lives in your work folder and is writable there; your global bindle (here, craft) is on read-only. In a session started from `~/acme`, ask:

> "Make a bindle for ~/acme, and attach craft here too."

Claude creates the bindle, suggests private terms (names that must never leave it) for you to pick from, and attaches both:
```
bindle new acme --at ~/acme/.bindle
bindle terms acme                    # names to keep inside it; add the ones that apply to private-terms.txt
bindle attach acme ~/acme --writable --repos
bindle attach craft ~/acme           # craft = ~/bindles/craft
```

**Promoting a lesson.** You build a skill at a meetup and bring it to work. At work you improve it, and want to show the better version at the next meetup, but work's version has your employer's conventions baked in. In the session where you improved it, ask:

> "Promote this lesson to craft."

Claude (the `/bindle:promote` skill) drafts a general rewrite, asks where it should go, and once you approve, puts it there in one step, after a check against the source bindle's private terms:
```
bindle promote acme draft.md --into craft --name small-prs --description "keep PRs small"
```
The original stays where it was. If a draft names one of the source's private terms, the promotion stops and shows where: a prompt to check, not a wall. If the term is fine to share, say so and Claude allows it for that promotion (`--allow <term>`). A possible secret is the one hard stop. The check matches names, so it can't catch a leak that's been paraphrased; it's a safety net alongside your approval, not a replacement for it.

[More scenarios](docs/reference.md#scenarios): a freelancer with two clients, a new machine, reminders for another domain, sharing your toolkit, and more.

## Links

- [docs/reference.md](docs/reference.md): the full reference (everyday use, CLI commands, configuration, safety, troubleshooting, scenarios)
- [docs/design.md](docs/design.md): the design and why it works this way; [issues](https://github.com/ghaldring9294/bindle/issues): open work and next steps
- [MIGRATION.md](MIGRATION.md): what Claude follows to move an existing setup into bindles
- **Contributing:** `python3 -m unittest discover -s tests` runs the unit tests (a fake `claude`, fast); `tests/e2e.sh` runs the main flow against the real Claude Code. CI runs the unit tests on macOS (Python 3.9), Linux and Windows for each release tag and pull request, or by hand from the Actions tab (Run workflow); run them locally before every commit. [AGENTS.md](AGENTS.md) orients AI agents working on this repo.
- **License:** MIT. See [LICENSE](LICENSE).
