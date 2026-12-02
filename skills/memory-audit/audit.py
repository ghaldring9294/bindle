#!/usr/bin/env python3
"""Collect facts about a folder's memories for a memory audit. No judgment: it measures, the model decides.

Usage: audit.py <memory-root> <out-dir> [--also <memory-root> ...]
  <memory-root>: a bindle (its memory/ and projects/ folders), or any folder of memory files.
  --also: other bindles or folders whose memories [[links]] may point to (a global bindle, say).
Writes <out-dir>/facts.md and facts.json; prints a short summary.

Python 3.9 standard library only; runs on macOS, Linux and Windows.
"""
import argparse
import json
import os
import re
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path

HOME = Path.home()
INDEX_NAMES = {"MEMORY.md", "index.md"}
MEMORY_DIRS = ("memory", "projects")
# Budgets for what loads every session. Claude Code warns when its memory files pass ~40,000 characters and loads
# only the first ~200 lines of an auto-memory MEMORY.md; these are deliberately tighter.
ALWAYS_LOADED_CHARS = 20000
INDEX_LINES = 60


def config_dir():
    """Where Claude Code keeps the user CLAUDE.md and transcripts: $CLAUDE_CONFIG_DIR when set, else ~/.claude."""
    base = (os.environ.get("CLAUDE_CONFIG_DIR") or "").strip()
    return Path(base) if base else HOME / ".claude"


def read(path):
    # Windows defaults to a legacy codec, and a CRLF checkout must parse like LF.
    return path.read_text(encoding="utf-8", errors="ignore").replace("\r\n", "\n")


def frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n?", text, re.S)
    if not m:
        return {}, text
    fm = {}
    for line in m.group(1).splitlines():
        k = re.match(r"\s*(name|description|type):\s*(.*)", line)
        if k:
            fm.setdefault(k.group(1), k.group(2).strip().strip('"'))
    return fm, text[m.end():]


def bases(root):
    """The folders holding memories: a bindle's memory/ and projects/, or the folder itself."""
    found = [root / d for d in MEMORY_DIRS if (root / d).is_dir()]
    return found or [root]


def md_files(root, index):
    for base in bases(root):
        for p in sorted(base.rglob("*.md")):
            hidden = any(part.startswith(".") for part in p.relative_to(base).parts)
            if not hidden and (p.name in INDEX_NAMES) == index:
                yield p


def git_date(root, path):
    try:
        out = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%cs", "--", str(path)],
                             capture_output=True, text=True).stdout.strip()
    except OSError:  # no git on PATH
        out = ""
    return out or "uncommitted"


def slugs(path, fm):
    return {s for s in (path.stem, fm.get("name", "")) if s}


def words(s):
    return set(re.findall(r"[a-z0-9]{4,}", s.lower()))


def transcript_reads():
    """Read-tool calls per memory file (parent/name), counted once per session."""
    reads, last = Counter(), {}
    pat = re.compile(r'"name":"Read","input":\{"file_path":"([^"]+\.md)"')
    for f in (config_dir() / "projects").glob("*/*.jsonl"):
        seen = set()
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        day = datetime.fromtimestamp(f.stat().st_mtime).date().isoformat()
        for m in pat.finditer(text):
            key = "/".join(re.split(r"[\\/]+", m.group(1))[-2:])  # Windows paths arrive JSON-escaped
            if key not in seen:
                seen.add(key)
                reads[key] += 1
                last[key] = max(last.get(key, ""), day)
    return reads, last


def always_loaded(start=None):
    """The user CLAUDE.md and everything it @-imports, recursively: (path, chars) pairs."""
    seen, out = set(), []

    def walk(p, depth):
        p = Path(os.path.expanduser(str(p))).resolve()
        if p in seen or depth > 5 or not p.is_file():
            return
        seen.add(p)
        text = read(p)
        out.append((str(p).replace(str(HOME), "~"), len(text)))
        for m in re.findall(r"^@(\S+)", text, re.M):
            walk(Path(m) if m.startswith("~") or Path(m).is_absolute() else p.parent / m, depth + 1)

    walk(start or config_dir() / "CLAUDE.md", 0)
    return out


def path_pattern():
    """Paths a memory names: ~/… or absolute paths under the home folder, in either slash style."""
    homes = {re.escape(str(HOME)), re.escape(HOME.as_posix())}
    stop = r"[^\s`)'\"*<>,;]+"
    return re.compile("(~[/\\\\]" + stop + "|(?:" + "|".join(sorted(homes)) + ")[/\\\\]" + stop + ")")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("root")
    ap.add_argument("out")
    ap.add_argument("--also", action="append", default=[])
    args = ap.parse_args()
    root, out = Path(args.root).expanduser().resolve(), Path(args.out).expanduser()
    also = [Path(a).expanduser().resolve() for a in args.also]
    out.mkdir(parents=True, exist_ok=True)

    known = set()  # every slug a [[link]] may resolve to
    for b in [root, *also]:
        for p in md_files(b, index=False):
            known |= slugs(p, frontmatter(read(p))[0])
        if (b / "projects").is_dir():  # [[<project>]] links to a project folder's index
            known |= {d.name for d in (b / "projects").iterdir() if d.is_dir()}

    reads, last_read = transcript_reads()
    paths_re = path_pattern()
    mems, inbound = [], Counter()
    for p in md_files(root, index=False):
        text = read(p)
        fm, body = frontmatter(text)
        links = re.findall(r"\[\[([^\]]+)\]\]", re.sub(r"`[^`]*`", "", body))  # skip examples in code spans
        for link in links:
            inbound[link] += 1
        named = {m.rstrip(".:") for m in paths_re.findall(text)}
        missing = sorted(m for m in named if not Path(os.path.expanduser(m)).exists())
        key = f"{p.parent.name}/{p.name}"
        mems.append({
            "file": p.relative_to(root).as_posix(), "slugs": sorted(slugs(p, fm)),
            "type": fm.get("type", "?"), "description": fm.get("description", ""),
            "lines": text.count("\n") + 1, "words": len(body.split()),
            "has_frontmatter": bool(fm), "has_why_how": "**Why:**" in body and "**How to apply:**" in body,
            "last_commit": git_date(root, p),
            "links_out": links, "broken_links": [link for link in links if link not in known],
            "missing_paths": missing,
            "session_reads": reads.get(key, 0), "last_read": last_read.get(key, ""),
        })
    for m in mems:
        m["links_in"] = sum(inbound[s] for s in m["slugs"])

    # Index checks: every memory listed in some index; every index link resolves.
    listed, dangling, index_lines = set(), [], {}
    for idx in md_files(root, index=True):
        t = read(idx)
        rel = idx.relative_to(root).as_posix()
        index_lines[rel] = sum(1 for line in t.splitlines() if line.strip().startswith("- "))
        for target in re.findall(r"\]\(([^)#\s]+\.md)\)", t):
            tp = (idx.parent / target).resolve()
            if tp.exists():
                listed.add(tp)
            else:
                dangling.append(f"{rel} -> {target}")
    orphans = [m["file"] for m in mems if (root / m["file"]).resolve() not in listed]

    # Duplicate candidates: overlapping description + body vocabulary.
    vocab = {m["file"]: words(m["description"] + " " + read(root / m["file"])) for m in mems}
    dups, files = [], list(vocab)
    for i, a in enumerate(files):
        for b in files[i + 1:]:
            if vocab[a] and vocab[b]:
                j = len(vocab[a] & vocab[b]) / len(vocab[a] | vocab[b])
                if j >= 0.25:
                    dups.append((round(j, 2), a, b))
    dups.sort(reverse=True)

    loaded = always_loaded()
    loaded_total = sum(c for _, c in loaded)
    warnings = []
    if loaded_total > ALWAYS_LOADED_CHARS:
        warnings.append(f"always-loaded context is {loaded_total} chars (budget {ALWAYS_LOADED_CHARS})")
    warnings += [f"{k} has {v} index lines (budget {INDEX_LINES})" for k, v in index_lines.items() if v > INDEX_LINES]

    facts = {"root": str(root), "memories": mems, "index_lines": index_lines, "dangling_index_links": dangling,
             "orphans": orphans, "duplicate_candidates": dups, "always_loaded": loaded, "warnings": warnings}
    (out / "facts.json").write_text(json.dumps(facts, indent=1), encoding="utf-8")

    L = [f"# Memory facts: {root.name} ({datetime.now().date()})", "",
         "Measured by audit.py; no judgment. Session reads count Read-tool calls in retained transcripts, one per "
         "session: a hint, not proof (index-loaded memories never show as reads; audits inflate counts).", "",
         "| File | Type | Words | Last commit | Reads (last) | Links in/out | Problems |", "|---|---|---|---|---|---|---|"]
    for m in mems:
        probs = []
        if not m["has_frontmatter"]:
            probs.append("no frontmatter")
        if not m["description"]:
            probs.append("no description")
        if m["type"] in ("feedback", "project") and not m["has_why_how"]:
            probs.append("no Why/How")
        if m["broken_links"]:
            probs.append("broken: " + ", ".join(m["broken_links"]))
        if m["missing_paths"]:
            probs.append("missing path: " + ", ".join(m["missing_paths"]))
        if m["file"] in orphans:
            probs.append("not in an index")
        L.append(f"| {m['file']} | {m['type']} | {m['words']} | {m['last_commit']} | {m['session_reads']} "
                 f"({m['last_read'] or '-'}) | {m['links_in']}/{len(m['links_out'])} | {'; '.join(probs)} |")
    L += ["", "## Warnings"] + ([f"- {w}" for w in warnings] or ["- none"])
    L += ["", f"## Always loaded: the user CLAUDE.md and its imports ({loaded_total} chars, budget {ALWAYS_LOADED_CHARS})"]
    L += [f"- {p}: {c}" for p, c in loaded]
    L += ["", "## Indexes (bullet lines)"] + [f"- {k}: {v}" for k, v in index_lines.items()]
    L += ["", "## Dangling index links"] + ([f"- {d}" for d in dangling] or ["- none"])
    L += ["", "## Duplicate candidates (vocabulary overlap >= 0.25)"] + ([f"- {j}: {a} <-> {b}" for j, a, b in dups] or ["- none"])
    (out / "facts.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    problems = sum(1 for m in mems if m["broken_links"] or m["missing_paths"] or not m["description"])
    print(f"{len(mems)} memories, {sum(index_lines.values())} index lines, {len(orphans)} orphans, "
          f"{len(dangling)} dangling index links, {problems} with broken links/paths or no description, "
          f"{len(dups)} duplicate candidates; always loaded {loaded_total} chars; {len(warnings)} warning(s) -> {out / 'facts.md'}")


if __name__ == "__main__":
    main()
