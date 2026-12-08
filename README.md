# bindle

[![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-support-yellow?logo=buymeacoffee)](https://buymeacoffee.com/ghaldring9294)

**Dotfiles for Claude Code, scoped by domain.** Your Claude Code context (rules, skills, memories) lives in git and follows you between machines, but each employer's or client's context stays in its own place, and nothing crosses from one to another unless you approve it.

[Install](#install) · [Getting started](#getting-started) · [How it works](#how-it-works) · [Full documentation](docs/reference.md)

<!-- TODO: demo GIF or short clip: make a domain bindle, save a memory, open it on another machine. -->

## Why I built it

I wanted to take my Claude context with me: in git, syncing on its own. That part is a solved problem, until you have one copy for personal projects and another for work.

I go to a lot of AI meetups. I'll build something there, take it to work to try it out and improve it, then want to share the better version at the next meetup. But how I work is mine: my craft, knowledge and experience. Work's repos, machines and business details are theirs, and I didn't want to carry a monolith full of them onto my personal computer.

So bindle splits context by **domain**. My **craft** is the toolkit I load everywhere, a portable `CLAUDE.md`. Each job or client gets its own bindle, used only in that job's folders. Moving something from one to another is deliberate: a general rewrite I approve, checked for private names and secrets. Guardrails, not walls: the only hard stop is a secret.

My work machine ended up as exactly that: my craft plus my work's bindle, and nothing else. The same split fits a freelancer or anyone with several clients: one bindle per client, each loaded only in that client's folders, which a project-scoped `CLAUDE.md` can't do.

## What it fills in

Claude Code's context is either per repo (`CLAUDE.md`) or global (`~/.claude/CLAUDE.md`). bindle adds:

- **Across repos:** "everything about this client, in all its repos, and nowhere else."
- **Across machines:** save a memory on your laptop, and it's there on your desktop.
- **Across domains:** a lesson moves only as a rewrite you approve, so the boundaries are worth trusting.

A side effect: each session loads only its own domain's context, not everything you've ever saved, so Claude reads less and what it reads is relevant. Small, separate bindles are also easier to keep lean: duplicates and stale memories stand out.

## Install

You need Claude Code 2.1.74 or later, git, and Python 3.9 or later, on macOS, Linux or Windows ([Windows notes](docs/reference.md#installing)). In Claude Code, run:

```
/plugin marketplace add https://github.com/ghaldring9294/bindle.git
/plugin install bindle@bindle --scope user
```

**If an update fails** (say, after bindle's history on GitHub was rewritten), reinstall; your bindles aren't touched:
```
/plugin marketplace remove bindle
/plugin marketplace add https://github.com/ghaldring9294/bindle.git
/plugin install bindle@bindle --scope user
```
Installed from a clone? `bindle update` follows a rewritten history by itself when you have no commits of your own there; if it refuses and you don't need them, run `git -C <clone> fetch`, then `git -C <clone> reset --hard @{upstream}`.

## Getting started

Start Claude Code in any folder. With no bindles yet, it offers `/bindle:onboard`, which sets you up step by step: your global bindle (craft), a first rule, a quick demo of a domain bindle, and a remote so it all travels. On another machine, it clones what you already have.

After that, ask Claude in your own words; you never need to type a `bindle` command:

| Ask | What happens |
|---|---|
| "make a bindle for ~/acme" | a new domain bindle, writable in that folder |
| "attach acme to every repo in ~/acme" | acme is on wherever you start Claude there |
| "make craft's rules apply everywhere" | craft loads in every session and subagent |
| "promote this lesson to craft" | Claude drafts a general version; it moves only once you approve |
| "remind me in globex to send the invoice" | a note waits for your next session in globex's folder |
| "what's on here?" | a summary of what's on, and anything wrong |

Changes to what's attached apply from your next session.

## How it works

A **bindle** is a git repo for one **domain** (an employer, a client, your side projects): its rules, skills, memories and notes. Technically, it's a Claude Code plugin with a few extra folders. **Attaching** one to a folder turns it on there. A folder has at most one **writable** bindle, where new memories go; the rest are read-only. A **global** bindle (craft, in these docs) is on everywhere. **Promotion** is the only way material moves between bindles.

A typical setup at work, launching Claude Code from `~/acme`:

```mermaid
flowchart LR
    F["~/acme<br/>(the folder you launch Claude from)"]
    A["acme bindle<br/>~/acme/.bindle"]
    C["craft bindle (global)<br/>your professional toolkit"]
    F -- "on, writable:<br/>new memories go here" --> A
    F -- "on, read-only:<br/>skills and rules only" --> C
```

No other domain's bindle loads at `~/acme`. That isn't a lock: Claude can still read files elsewhere if you ask. It just doesn't reach for them automatically, and what loads by default is what shapes its answers. More in [Everyday use](docs/reference.md#everyday-use), [Scenarios](docs/reference.md#scenarios) and [the design](docs/design.md).

## Coming from one big CLAUDE.md

Ask Claude to "move my setup into bindles". It follows [MIGRATION.md](MIGRATION.md): it takes stock of what you have, proposes where each piece belongs, and moves nothing until you approve. Nothing is deleted. The general part becomes your global bindle; each employer's or client's part becomes its own bindle. From then on, promote lessons that turn out to be general, and move habits that turn out to be one client's. To trim what doesn't earn its keep, now or any time, ask Claude to "audit my memories" (`/bindle:memory-audit`).

## Links

- [Reference](docs/reference.md): everyday use, CLI commands, configuration, safety, troubleshooting, scenarios
- [Design](docs/design.md): why it works this way; [issues](https://github.com/ghaldring9294/bindle/issues): open work and next steps
- [Contributing](AGENTS.md): layout, rules and how to run the tests
- **License:** MIT. See [LICENSE](LICENSE).
