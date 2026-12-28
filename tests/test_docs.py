"""The docs and the version match the code. Shared fixture: tests/support.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import (  # noqa: E402
    bindle, contextlib, importlib, io, mock, os, Path, subprocess, tempfile, unittest,
)


def all_options(parser, prefix=""):
    """(command, --option) for every subcommand, nested ones included (outbox add)."""
    import argparse
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, sub in action.choices.items():
                yield from all_options(sub, f"{prefix} {name}".strip())
        elif prefix and action.help != argparse.SUPPRESS:  # hidden options are internal, not for docs
            for option in action.option_strings:
                if option.startswith("--") and option != "--help":
                    yield prefix, option


def example_commands(text):
    """`bindle ...` commands inside fenced code blocks, split at && and ; (placeholders like <folder> are fine)."""
    import re
    for block in re.findall(r"```[^\n]*\n(.*?)```", text, re.S):
        for line in block.splitlines():
            for part in re.split(r"&&|;", line):
                part = part.strip()
                if part.startswith("bindle ") or part == "bindle":
                    yield part


class DocsTest(unittest.TestCase):
    # The reference doc is how people learn the commands; a command it doesn't list is one nobody finds.
    def test_reference_lists_every_command(self):
        reference = (bindle.BASE / "docs" / "reference.md").read_text(encoding="utf-8")
        parser_cmds = ["install", "new", "attach", "detach", "doctor", "sync", "update", "upgrade", "outbox add", "outbox list", "collect", "terms", "outbox clean", "outbox remove", "list", "promote", "session-check", "global", "machine", "leaks"]
        import argparse
        sub = next(a for a in bindle.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
        self.assertEqual(sorted(sub.choices), sorted({c.split()[0] for c in parser_cmds}))
        for c in parser_cmds:
            self.assertIn(f"`bindle {c}", reference, c)

    # Asked "what is bindle?", Claude answers from /bindle; the four-parts framing must stay in its guide.
    def test_the_bindle_command_gives_the_four_parts(self):
        guide = (bindle.BASE / "commands" / "bindle.md").read_text(encoding="utf-8").split("## The model")[0]
        for part in ("Git-portable", "Domain-scoped", "Guarded boundaries", "Intentional movement"):
            self.assertIn(f"**{part}:**", guide, part)

    # /bindle is how Claude learns which tools exist and what each takes; the server's schema is what it can
    # actually call. A tool or argument in one and not the other is a call that fails, or a feature never used.
    def test_the_bindle_command_names_every_tool_with_the_arguments_the_server_takes(self):
        import importlib.machinery
        import re
        loader = importlib.machinery.SourceFileLoader("bindle_server", str(bindle.BASE / "bin" / "bindle-server"))
        server = importlib.util.module_from_spec(importlib.util.spec_from_loader("bindle_server", loader))
        loader.exec_module(server)
        guide = (bindle.BASE / "commands" / "bindle.md").read_text(encoding="utf-8")
        written = {m.group(1): {a.strip() for a in m.group(2).split(",") if a.strip()}
                   for m in re.finditer(r"\*\*([a-z_]+)\*\*\(([^)]*)\)", guide)}
        for tool in server.TOOLS:
            schema = tool["inputSchema"]
            takes = {a if a in schema.get("required", []) else f"{a}?" for a in schema.get("properties", {})}
            self.assertEqual(written.get(tool["name"]), takes, f"commands/bindle.md and the server disagree on {tool['name']}")
        self.assertEqual(sorted(written), sorted(t["name"] for t in server.TOOLS))

    # AGENTS.md is how an agent finds its way around this repo; a module or script it doesn't name gets
    # reimplemented or missed, and a path that no longer exists sends it looking in the wrong place.
    def test_agents_md_names_every_module_and_script_and_only_real_paths(self):
        import re
        agents = (bindle.BASE / "AGENTS.md").read_text(encoding="utf-8")
        named = set(re.findall(r"`([^`]+)`", agents))
        for module in (bindle.BASE / "bindle").glob("*.py"):
            if module.name != "__init__.py":
                self.assertTrue({module.name, f"bindle/{module.name}"} & named, f"AGENTS.md doesn't name {module.name}")
        for script in (bindle.BASE / "bin").iterdir():
            if script.is_file():
                self.assertIn(f"bin/{script.name}", named, f"AGENTS.md doesn't name bin/{script.name}")
        for term in named:
            # Paths in this repo: a top-level part that exists here (memory/ and notes/ describe a bindle, not this repo).
            if "/" in term and " " not in term and not term.startswith(("~", ".", "/")) \
                    and (bindle.BASE / term.split("/")[0]).exists():
                self.assertTrue((bindle.BASE / term).exists(), f"AGENTS.md names {term}, which doesn't exist")
            elif term.endswith(".py") and "/" not in term:
                self.assertTrue((bindle.BASE / "bindle" / term).exists(), f"AGENTS.md names {term}, which doesn't exist")

    # An option that the reference doesn't mention is one people never use. The /bindle command uses MCP tool
    # args (not --option format), so it's checked separately above.
    def test_every_option_is_in_the_reference(self):
        reference = (bindle.BASE / "docs" / "reference.md").read_text(encoding="utf-8")
        missing = [f"docs/reference.md doesn't mention `bindle {command} {option}`"
                   for command, option in all_options(bindle.build_parser())
                   if option not in reference]
        self.assertEqual(missing, [])

    # Example commands are what people and agents copy; one the CLI no longer accepts fails at the worst moment.
    # The /bindle command and promote skill use MCP tools now, not CLI syntax, so they aren't checked here.
    def test_every_example_command_parses(self):
        import shlex
        files = ["README.md", "MIGRATION.md", str(Path("docs") / "reference.md")]
        for rel in files:
            for line in example_commands((bindle.BASE / rel).read_text(encoding="utf-8")):
                with self.subTest(file=rel, line=line):
                    err = io.StringIO()
                    try:
                        with contextlib.redirect_stderr(err):
                            bindle.build_parser().parse_args(shlex.split(line, comments=True)[1:])
                    except SystemExit:
                        error = err.getvalue().strip().splitlines()[-1]
                        # A template like `--kind memory|skill|note` or `--kind …` names a real option with a placeholder value.
                        if "invalid choice" in error and any(c in error.split("'")[1] for c in "|…<"):
                            continue
                        self.fail(f"{rel}: `{line}` doesn't parse: {error}")

    # Claude follows a pointer like README's "If an update fails" to carry out a request (a rename, a failed
    # update). When the section has moved to another doc, the pointer sends it to a page without the steps.
    def test_every_cited_section_is_in_the_doc_it_names(self):
        import re
        guides = [bindle.BASE / "MIGRATION.md", *sorted((bindle.BASE / "commands").glob("*.md")),
                  *sorted((bindle.BASE / "skills").glob("*/SKILL.md"))]
        cited = 0
        for guide in guides:
            text = guide.read_text(encoding="utf-8")
            for doc, section in re.findall(r"`?(README|docs/\w+\.md)`?(?:'s|,) \"([^\"]+)\"", text):
                cited += 1
                target = "README.md" if doc == "README" else doc
                with self.subTest(guide=guide.name, cites=f'{doc}: "{section}"'):
                    self.assertIn(section, (bindle.BASE / target).read_text(encoding="utf-8"))
        self.assertGreater(cited, 2, "the pattern no longer finds the citations it is here to check")

    # Each of these four loads on its own (a skill, the command, the migration guide), so each carries the rule
    # in full. A copy edited alone means the person is asked one way in onboarding and another in promotion.
    def test_the_select_rule_reads_the_same_wherever_it_is_given(self):
        import re
        copies = {}
        for rel in ("MIGRATION.md", "commands/bindle.md", "skills/promote/SKILL.md", "skills/onboard/SKILL.md"):
            found = re.findall(r"\*\*Ask choices as a select\.\*\*[^\n]*", (bindle.BASE / rel).read_text(encoding="utf-8"))
            self.assertEqual(len(found), 1, f"{rel} should give the rule once")
            copies[rel] = found[0]
        first = copies["commands/bindle.md"]
        for rel, copy in copies.items():
            self.assertEqual(copy, first, f"{rel} differs from commands/bindle.md")

    # The reference's tree is how a person learns what each file in their bindle is for. A file `bindle new`
    # creates that the tree leaves out is one they can't look up, and may delete or edit by mistake.
    def test_the_reference_layout_names_everything_a_new_bindle_holds(self):
        import re
        reference = (bindle.BASE / "docs" / "reference.md").read_text(encoding="utf-8")
        tree = re.search(r"\*\*A bindle's layout:\*\*\n\n```\n(.*?)```", reference, re.S).group(1)
        for entry in sorted((bindle.BASE / "templates" / "bindle").iterdir()):
            name = entry.name + ("/" if entry.is_dir() else "")
            with self.subTest(entry=name):
                self.assertRegex(tree, rf"(?m)(^| ){re.escape(name)}( |<|$)")

    # People trim `rules.md` and their index to the size the docs give. A limit changed in the code but not
    # in the docs has them trimming to the wrong number, or told "too long" under the size they were promised.
    def test_the_character_limits_in_the_docs_are_the_codes(self):
        import re
        ours = {f"{n:,}" for n in (bindle.RULES_LIMIT, bindle.core.HOOK_OUTPUT_LIMIT,
                                   bindle.global_rules.GLOBAL_RULES_WARN)}
        claude_codes = {"40,000"}  # Claude Code's own warning for memory files, which the design doc reasons from
        seen = set()
        for rel in ("docs/reference.md", "docs/design.md", "commands/bindle.md"):
            text = (bindle.BASE / rel).read_text(encoding="utf-8")
            for number in re.findall(r"\b(\d{1,3},\d{3})(?:[ -]characters?\b|[;,.] )", text):
                seen.add(number)
                with self.subTest(doc=rel, number=number):
                    self.assertIn(number, ours | claude_codes)
        self.assertEqual(seen - claude_codes, ours, "a limit in the code that no doc states, or the pattern misses it")

    # Sync commits these folders without asking. A doc that leaves one out has a person believing their notes
    # stay local; one that adds a folder has them waiting for a commit that never comes.
    def test_the_docs_list_exactly_the_folders_sync_commits(self):
        import re
        import bindle.hook
        synced = {f"{folder}/" for folder in bindle.hook.SYNCED}
        found = 0
        for rel in ("docs/reference.md", "docs/design.md"):
            text = (bindle.BASE / rel).read_text(encoding="utf-8")
            for run in re.findall(r"`memory/`(?:, `\w+/`)* and `\w+/`", text):
                found += 1
                with self.subTest(doc=rel, lists=run):
                    self.assertEqual(set(re.findall(r"`(\w+/)`", run)), synced)
        self.assertGreaterEqual(found, 4, "the pattern no longer finds the sentences it is here to check")

    # The README is the front page and the reference the full guide; both say how to install. Someone who
    # follows one and hits a problem reads the other, and must not find a different requirement or command.
    def test_the_readme_and_the_reference_give_the_same_install(self):
        import re
        readme = (bindle.BASE / "README.md").read_text(encoding="utf-8")
        reference = (bindle.BASE / "docs" / "reference.md").read_text(encoding="utf-8")
        needs = r"You need Claude Code [\d.]+ or later, git, and Python [\d.]+ or later"
        self.assertEqual(re.search(needs, readme).group(0), re.search(needs, reference).group(0))
        install = re.search(r"```\n(/plugin marketplace add [^\n]+\n/plugin install [^\n]+\n)```", readme).group(1)
        self.assertIn(install, reference)
        # The oldest Python the docs promise is one CI runs the tests on.
        python = re.search(r"Python ([\d.]+) or later", readme).group(1)
        self.assertIn(f'"{python}"', (bindle.BASE / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8"))

    # People read the changelog to decide whether to run `bindle upgrade`; a release without its entry hides that.
    # Changes merged since the last release wait under Unreleased, above it: a change doesn't pick a version
    # number, so two written at once can't both claim the next one.
    def test_the_newest_numbered_changelog_entry_is_this_version(self):
        changelog = (bindle.BASE / "CHANGELOG.md").read_text(encoding="utf-8")
        entries = [line for line in changelog.splitlines() if line.startswith("## ")]
        self.assertNotIn("## Unreleased", entries[1:], "Unreleased goes above every release")
        newest = next(line for line in entries if line != "## Unreleased")
        self.assertTrue(newest.startswith(f"## {bindle.VERSION} "), f"{newest!r} isn't version {bindle.VERSION}")

    # A release names the Unreleased section; an empty one would publish a version with nothing to read.
    def test_a_release_names_the_unreleased_section_and_refuses_an_empty_one(self):
        spec = importlib.util.spec_from_file_location("release", bindle.BASE / "tools" / "release.py")
        release = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(release)
        log = "# Changelog\n\n## Unreleased\n\n- A change.\n\n## 1.2.3 (2026-01-01)\n\n- Older.\n"
        self.assertEqual(release.name_unreleased(log, "1.3.0", "2026-02-02"),
                         "# Changelog\n\n## 1.3.0 (2026-02-02)\n\n- A change.\n\n## 1.2.3 (2026-01-01)\n\n- Older.\n")
        self.assertEqual([release.next_version("1.2.3", s) for s in ("patch", "minor", "major")], ["1.2.4", "1.3.0", "2.0.0"])
        for bad in ("# Changelog\n\n## Unreleased\n\n## 1.2.3 (2026-01-01)\n", "# Changelog\n\n## 1.2.3 (2026-01-01)\n"):
            with self.assertRaises(SystemExit):
                release.name_unreleased(bad, "1.3.0", "2026-02-02")
        # The whole run, on a copy: it writes the two files, and nothing else here runs those lines on Python 3.9.
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / ".claude-plugin").mkdir()
            (base / ".claude-plugin" / "plugin.json").write_text('{\n  "name": "bindle",\n  "version": "1.2.3"\n}\n', encoding="utf-8")
            (base / "CHANGELOG.md").write_text(log, encoding="utf-8")
            with mock.patch.object(release, "BASE", base), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(release.main(["minor"]), 0)
            self.assertEqual((base / ".claude-plugin" / "plugin.json").read_bytes(), b'{\n  "name": "bindle",\n  "version": "1.3.0"\n}\n')
            self.assertIn(b"## 1.3.0 (", (base / "CHANGELOG.md").read_bytes())

    # Claude Code's own output carries a tick, which `update` relays; in the machine's code page on Windows that
    # raised an error and stopped the command halfway. A folder name outside that code page does the same.
    def test_output_to_a_pipe_is_utf8_whatever_the_machines_code_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(os.path.realpath(tmp)) / "a \u2192 b \u2714"
            folder.mkdir()
            env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
            env.update({"BINDLE_HOME": str(Path(tmp) / "bindles"), "CLAUDE_CONFIG_DIR": str(Path(tmp) / "config"), "BINDLE_UPDATE_CHECK": "off"})
            out = subprocess.run([sys.executable, str(bindle.BASE / "bin" / "bindle"), "doctor", str(folder)], env=env, capture_output=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("a \u2192 b \u2714", out.stdout.decode("utf-8"))

    # Typing `bindle` alone is how people discover the commands; an error there is a dead end.
    def test_bare_bindle_prints_every_command(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(bindle.main([]), 0)
        for c in ("attach", "detach", "list", "doctor", "outbox", "collect", "terms"):
            self.assertIn(c, out.getvalue())

    # /bindle is what Claude reads to operate bindle for someone; an operation missing there is one Claude
    # guesses at or doesn't know to offer. MCP tools cover most commands; install and session-check are CLI-only.
    def test_the_bindle_command_tells_claude_every_operation(self):
        guide = (bindle.BASE / "commands" / "bindle.md").read_text(encoding="utf-8")
        import argparse
        sub = next(a for a in bindle.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
        mcp_tool_names = {"list", "doctor", "attach", "detach", "new", "sync", "update", "upgrade",
                          "promote", "terms", "collect", "global", "machine", "leaks"}
        cli_only = {"install", "session-check"}
        for c in sub.choices:
            if c == "outbox":
                for sub_cmd in ("add", "list", "clean", "remove"):
                    self.assertIn(f"outbox_{sub_cmd}", guide, f"outbox_{sub_cmd}")
            elif c in mcp_tool_names:
                self.assertIn(f"**{c}**", guide, c)
            elif c in cli_only:
                self.assertIn(f"`bindle {c}", guide, c)
            else:
                self.fail(f"command {c!r} not accounted for in MCP tools or CLI-only")


if __name__ == "__main__":
    unittest.main()
