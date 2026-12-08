---
name: memory-audit
description: Audit a bindle's (or any folder's) memories and keep them lean. Use when the user asks to audit, review, clean up, prune, dedupe or reorganize memories ("audit my memories"), says memory or CLAUDE.md is getting long, `bindle doctor` warns that a bindle's rules and memory index are large, or a session-start index looks bloated. Measures with a script, judges each memory against "does it earn its keep", proposes calls in a worksheet, and changes nothing until the user approves.
---

# Memory audit

A memory earns its keep when a future session would act differently without it **and** couldn't find it quickly in code, docs or a ticket. Everything else is cost: what loads every session costs context every session; what doesn't still costs recall accuracy.

The person decides; you measure, judge and propose. Change nothing until they approve.

## 1. Set up

- **Target:** the bindle or folder the person names. Default: the bindle writable here (the `doctor` tool says which). A global bindle's rules and index load in every session, so it's the usual target when `doctor` warns about size. Someone not on bindle yet can audit Claude Code's own memory folder for a project.
- **Other bindles** whose memories the target's `[[links]]` may point to (usually a global one): from the `list` tool.
- **Work folder:** `notes/memory-audit-<date>/` in the target bindle when it's writable here; otherwise in the bindle writable here; with neither, a folder the person picks. The worksheet is its `README.md`. Never write into a read-only bindle, not even the worksheet.

## 2. Measure (script, not judgment)

Run `audit.py` from this skill's folder (`python3`; on Windows `py -3` or `python`):

```
python3 <this skill's folder>/audit.py <target> <work folder> --also <other bindle> ...
```

It writes `facts.md` (and `facts.json`): per memory its type, words, last commit, transcript reads, links in and out, broken links, missing paths, a missing index entry and missing **Why:**/**How to apply:** lines; index sizes, dangling index links, duplicate candidates, and the always-loaded context (the user `CLAUDE.md` and its `@` imports) against a budget. Treat reads as a hint only: index-loaded memories never show as reads, and audits inflate them. A path missing here may exist on another machine: check before calling it stale.

## 3. Judge each memory

Read every memory (delegate to subagents when there are many). Give each one call with a one-line reason:

| Call | When |
|---|---|
| **K** keep | passes the test |
| **T** trim | the core earns its keep; the rest is readable from code or docs |
| **M** merge → X | says what another memory says; keep the better-placed one |
| **P** prune | fails the test: test leftovers, finished work, status snapshots, inventories of code, facts in a repo's own docs |
| **P → pointer** | the source of truth is elsewhere: replace with one index line naming it |
| **↑** promote | true outside this domain: `/bindle:promote`, then prune here |
| **R** → repo | a team rule about one repo that its own agent rules lack: propose adding it there, then a pointer here |
| **?** | the person decides |

Also look for:
- **Contradictions** between memories, or with `rules.md` or `CLAUDE.md`: show both, recommend one (the more recent or better tested) and ask; never blend them or leave both standing.
- **Repeats of a rule:** fold into the rule; the memory adds only examples, if any.
- **Repo agent rules:** check a memory about a repo against that repo's own agent rules (`AGENTS.md`, `CLAUDE.md`, a rules folder and its index, `docs/`). Read them on the repo's main branch, not a checkout that may sit on another branch.
  - It restates a repo rule: **P → pointer** (the repo's file is the source of truth, and teammates and their agents see it).
  - It contradicts a repo rule: a contradiction (above); the fix may belong in the repo.
  - It holds a team rule the repo lacks (a review norm, a CI gate, a convention every contributor needs): **R**, listed with the rule file it would go in. Adding it is a repo change, so it's a proposal for the person to make in a PR, never written from the audit.
  - Only the person's own preferences, history or setup stay memory-only.
- **Wrong home:** one domain's specifics in a global bindle (a leak), general lessons in a domain (promote), memories about one project outside `projects/<name>/`, facts true on one machine without naming it.
- **Status in memory:** dates, "current state" and "next steps" belong in the work's notes; memory keeps the durable decision and why.
- **Weak descriptions:** the description decides recall; rewrite vague ones.
- **Size:** a memory over ~150 words is usually two memories or an inventory; an index over budget gets grouped by project, with an index per project.
- **Always-loaded budget:** over budget, every always-loaded line must justify being in every session; move the rest to memories read on demand.

**rules.md pass** (when the target is a global bindle, or the person asks): judge each rule in `rules.md` and each file it imports, since all of it loads in every session. Call each K / T / M / ? with a reason: does it still change behaviour? Is it repeated in another rule, in a memory, or in what bindle writes into the user `CLAUDE.md`? Does it contradict a memory or skill (recommend one; the person decides)? Draft the result as one diff of `rules.md`; if the bindle keeps a log of rule changes, add an entry with the why.

Verify before calling anything stale or derivable: check the code, git history or doc. If a repo isn't on this machine, say so and mark the call unverified.

## 4. Worksheet and approval

The worksheet (`README.md` in the work folder) holds: status, numbers (before → proposed), **questions first** (contradictions, unknowns), the calls table, the **R** list (rule, repo, rule file), a mechanical batch (frontmatter cleanup, index line updates: done by a script), and what's next. Show the person the questions and the summary; change nothing until they approve (edits per call are fine).

## 5. Apply

- Mechanical batch first (by script), then merges, trims, prunes and promotions, in small commits. A bindle that's read-only here changes only through `/bindle:promote`: draft the change there, and the person reviews it.
- Approved **R** calls become repo PRs for the person to open, or next steps in the worksheet; the memory becomes a pointer once the rule has merged.
- Keep every index current as you go; repoint `[[links]]` to a merged memory.
- Rerun `audit.py` and record before → after in the worksheet.
