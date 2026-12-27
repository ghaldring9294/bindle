"""bindle global, bindle machine and the memory audit. Shared fixture: tests/support.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import (  # noqa: E402
    bindle, BindleTest, json, mock, os, rmtree, shutil, subprocess, tempfile, unittest,
)


class GlobalRulesTest(BindleTest):
    """`bindle global` puts a bindle's rules.md into the user CLAUDE.md, the one place every session and subagent
    reads. That file is the person's own, so outside bindle's block it must never change."""

    def setUp(self):
        super().setUp()
        self.craft = self.make_bindle("craft")
        (self.craft / "rules.md").write_text("Prefer small PRs.\n", encoding="utf-8")
        self.md = self.tmp / "claude-config" / "CLAUDE.md"

    def imports(self):
        return bindle.core.hooks().global_imports(bindle.core.hooks().decode_text(self.md.read_bytes())[0])

    def roots(self):
        return bindle.core.hooks().global_roots(bindle.core.hooks().decode_text(self.md.read_bytes())[0])

    def run_rules(self, b, folder):
        return self.run_bindle_hook(b, folder, "rules").stdout

    def user_settings(self):
        return json.loads((self.tmp / "claude-config" / "settings.json").read_text(encoding="utf-8"))

    # Global reaches every session on the machine, so the person must be able to see what it brings before saying
    # yes, and a preview must not install the plugin or touch their CLAUDE.md.
    def test_global_dry_run_says_what_would_load_and_changes_nothing(self):
        (self.craft / "skills/tidy").mkdir(parents=True)
        (self.craft / "skills/tidy/SKILL.md").write_text("---\nname: tidy\n---\n", encoding="utf-8")
        log_before = self.log.read_text(encoding="utf-8") if self.log.exists() else ""
        code, out = self.run_cli("global", "craft", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("every session", out)
        self.assertIn("craft:tidy", out)
        self.assertFalse(self.md.exists())
        self.assertEqual(self.log.read_text(encoding="utf-8") if self.log.exists() else "", log_before)
        self.assertEqual(self.run_cli("global", "craft", "--off", "--dry-run")[0], 1)

    # Global means the whole bindle: agents and skills kept in craft must reach every folder, as its rules do.
    def test_installs_the_plugin_at_user_scope_and_off_removes_it(self):
        self.run_cli("global", "craft")
        self.assertTrue(self.user_settings()["enabledPlugins"]["craft@bindle-craft"])
        self.assertIn("--scope user", self.log.read_text(encoding="utf-8"))
        self.run_cli("global", "craft", "--off")
        self.assertFalse(self.user_settings().get("enabledPlugins", {}).get("craft@bindle-craft"))

    # Craft is on in every folder now, so it must be locked in every folder, or a session anywhere could edit it
    # directly instead of promoting; a bindle that can be writable mustn't be, or its own writable folder breaks.
    def test_locks_an_explicit_writes_bindle_everywhere_but_not_one_that_can_be_writable(self):
        self.run_cli("global", "craft")
        self.assertNotIn("permissions", self.user_settings())  # craft here takes implicit writes
        self.run_cli("global", "craft", "--off")
        meta = json.loads((self.craft / "bindle.json").read_text(encoding="utf-8")); meta["writes"] = "explicit"
        (self.craft / "bindle.json").write_text(json.dumps(meta), encoding="utf-8")
        self.run_cli("global", "craft")
        self.assertEqual(self.user_settings()["permissions"]["deny"], bindle.core.lock_rules(self.craft))
        self.run_cli("global", "craft", "--off")
        self.assertNotIn("permissions", self.user_settings())

    # A bindle made global before 0.37.0 has only the imports; running global again must add the plugin, and
    # doctor must say to.
    def test_rerunning_global_installs_a_missing_plugin(self):
        self.run_cli("global", "craft")
        settings = self.user_settings(); settings["enabledPlugins"].pop("craft@bindle-craft")
        (self.tmp / "claude-config" / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
        self.assertIn("bindle global craft", self.run_cli("doctor", self.folder())[1])
        code, out = self.run_cli("global", "craft")
        self.assertIn("now installed at user scope", out)
        self.assertTrue(self.user_settings()["enabledPlugins"]["craft@bindle-craft"])

    # A first machine may have no user CLAUDE.md (or config folder) yet; global must still work there.
    def test_creates_the_file_when_missing(self):
        self.assertEqual(self.run_cli("global", "craft")[0], 0)
        # The index too: as-needed memories are only reachable when every session sees their index.
        self.assertEqual([str(p) for p in self.imports()],
                         [str(self.craft / "rules.md"), str(self.craft / "memory" / "MEMORY.md")])

    # The person's own instructions live in this file; losing or reformatting a byte of them is silent damage.
    def test_keeps_the_persons_text_byte_for_byte_and_off_restores_it(self):
        for original in ("# Mine\n\nBe brief. Café ✓\n", "# Mine\n\n", "x\n"):
            with self.subTest(original=original):
                self.md.parent.mkdir(exist_ok=True)
                self.md.write_bytes(original.encode("utf-8"))
                self.run_cli("global", "craft")
                self.assertTrue(self.md.read_bytes().startswith(original.encode("utf-8")))
                self.run_cli("global", "craft", "--off")
                self.assertEqual(self.md.read_bytes(), original.encode("utf-8"))

    # People run setup steps again on each machine; a second run must not add a second import or touch the file.
    def test_running_it_twice_changes_nothing(self):
        self.md.parent.mkdir()
        self.md.write_text("mine\n", encoding="utf-8")
        self.run_cli("global", "craft")
        once = self.md.read_bytes()
        code, out = self.run_cli("global", "craft")
        self.assertEqual((code, self.md.read_bytes()), (0, once))
        self.assertIn("already global", out)

    # Turning one bindle off must leave the other's rules loading everywhere.
    def test_two_bindles_share_one_block_and_off_removes_only_one(self):
        personal = self.make_bindle("personal")
        self.run_cli("global", "craft")
        self.run_cli("global", personal)
        self.assertEqual(self.roots(), [self.craft, personal])
        self.assertEqual(self.md.read_text(encoding="utf-8").count("bindle global: start"), 1)
        self.run_cli("global", "craft", "--off")
        self.assertEqual(self.roots(), [personal])

    # Windows editors write CRLF; mixing in LF lines makes the file look changed everywhere in a diff tool.
    def test_a_crlf_file_stays_crlf(self):
        self.md.parent.mkdir()
        self.md.write_bytes(b"one\r\ntwo\r\n")
        self.run_cli("global", "craft")
        data = self.md.read_bytes()
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))
        self.run_cli("global", "craft", "--off")
        self.assertEqual(self.md.read_bytes(), b"one\r\ntwo\r\n")

    # Some Windows editors save UTF-16 with a byte-order mark; rewriting it as UTF-8 would garble the person's text.
    def test_the_files_encoding_is_kept(self):
        self.md.parent.mkdir()
        original = b"\xff\xfe" + "mine é\r\n".encode("utf-16-le")
        self.md.write_bytes(original)
        self.run_cli("global", "craft")
        self.assertTrue(self.md.read_bytes().startswith(original))
        self.assertEqual(self.roots(), [self.craft])
        self.run_cli("global", "craft", "--off")
        self.assertEqual(self.md.read_bytes(), original)

    # A file bindle can't read as text could be anything; rewriting it would destroy it.
    def test_refuses_a_file_it_cant_read_or_a_broken_block(self):
        self.md.parent.mkdir()
        for content in (b"caf\xe9\n", b"<!-- bindle global: start -->\n<!-- bindle global: start -->\n<!-- bindle global: end -->\n"):
            with self.subTest(content=content):
                self.md.write_bytes(content)
                code, out = self.run_cli("global", "craft")
                self.assertEqual(code, 1, out)
                self.assertEqual(self.md.read_bytes(), content)

    # Many people keep ~/.claude/CLAUDE.md as a link into a dotfiles repo; replacing the link would cut it off.
    def test_writes_through_a_linked_claude_md(self):
        real_file = self.tmp / "dotfiles" / "CLAUDE.md"
        real_file.parent.mkdir()
        real_file.write_text("mine\n", encoding="utf-8")
        self.md.parent.mkdir()
        try:
            self.md.symlink_to(real_file)
        except OSError:
            self.skipTest("symlinks need extra rights here")
        self.run_cli("global", "craft")
        self.assertTrue(self.md.is_symlink())
        self.assertIn("craft", real_file.read_text(encoding="utf-8"))

    # A user name with a space (common on Windows) must still give an import Claude Code reads as one path.
    def test_a_path_with_a_space_round_trips(self):
        code, out = self.run_cli("new", "spaced", "--at", self.tmp / "my bindles" / "spaced")
        self.assertEqual(code, 0, out)
        self.run_cli("global", self.tmp / "my bindles" / "spaced")
        self.assertIn("my\\ bindles", self.md.read_text(encoding="utf-8"))
        self.assertTrue(bindle.core.hooks().imported_globally(self.tmp / "my bindles" / "spaced"))

    # Claude Code reads the user CLAUDE.md from $CLAUDE_CONFIG_DIR when it's set, else ~/.claude; writing anywhere
    # else would do nothing.
    def test_finds_the_user_claude_md_where_claude_code_does(self):
        self.assertEqual(bindle.core.hooks().user_claude_md(), self.md)
        os.environ["CLAUDE_CONFIG_DIR"] = ""
        try:
            self.assertEqual(bindle.core.hooks().user_claude_md(), Path.home() / ".claude" / "CLAUDE.md")
        finally:
            os.environ["CLAUDE_CONFIG_DIR"] = self.env["CLAUDE_CONFIG_DIR"]

    # Where a global bindle is also attached, its hook printing rules.md too would load every rule twice;
    # turning global off must bring the hook's copy back, or the rules vanish there.
    def test_the_hook_skips_rules_a_global_import_already_loads(self):
        f = self.folder()
        self.run_cli("attach", "craft", f)
        self.run_cli("global", "craft")
        self.assertEqual(self.run_rules(self.craft, f).strip(), "")
        self.run_cli("global", "craft", "--off")
        self.assertIn("Prefer small PRs.", self.run_rules(self.craft, f))

    # A bindle that moved leaves an import of nothing: its rules silently stop loading in every session.
    def test_doctor_flags_an_import_of_a_bindle_that_moved_and_off_by_path_clears_it(self):
        self.run_cli("global", "craft")
        moved = self.tmp / "bindles" / "craft"
        shutil.move(str(self.craft), str(moved))
        code, out = self.run_cli("doctor", self.folder())
        self.assertEqual(code, 1)
        self.assertIn(f"bindle global --off {bindle.core.quote(str(self.craft))}", out)
        self.assertIn("aren't loading", self.run_cli("session-check", self.folder())[1])
        self.run_cli("global", "--off", self.craft)
        self.assertEqual(self.imports(), [])

    # Where a global bindle is attached read-only, its hook showing the memory index too would load it twice.
    def test_the_hook_skips_a_memory_index_a_global_import_already_loads(self):
        f = self.folder()
        (self.craft / "memory" / "MEMORY.md").write_text("- [small-prs](small-prs.md) — keep PRs small\n", encoding="utf-8")
        self.run_cli("attach", "craft", f)
        start = lambda: self.run_bindle_hook(self.craft, f, "session-start").stdout
        self.assertIn("keep PRs small", start())
        self.run_cli("global", "craft")
        self.assertNotIn("keep PRs small", start())

    # 0.29 imported only rules.md; a block left from then keeps craft's memories out of every session, silently.
    def test_doctor_flags_a_block_from_an_older_bindle_and_running_global_again_fixes_it(self):
        self.md.parent.mkdir()
        self.md.write_text(f"mine\n\n{bindle.global_rules.HEADER}\n{bindle.core.hooks().import_line(self.craft / 'rules.md')}\n"
                           f"{bindle.core.hooks().GLOBAL_END}\n", encoding="utf-8")
        code, out = self.run_cli("doctor", self.folder())
        self.assertEqual(code, 1)
        self.assertIn("bindle global craft", out)
        self.run_cli("global", "craft")
        self.assertEqual(len(self.imports()), 2)
        self.assertTrue(self.md.read_text(encoding="utf-8").startswith("mine\n\n"))
        self.assertNotIn("isn't what this bindle writes", self.run_cli("doctor", self.folder())[1])

    # Global rules load into every session and subagent, so their size is paid many times over; but the hook's
    # 10k cap no longer applies, so the attached-rules problem mustn't fire for them.
    def test_doctor_warns_about_a_large_global_rules_md_instead_of_the_hook_cap(self):
        f = self.folder()
        self.run_cli("attach", "craft", f)
        (self.craft / "rules.md").write_text("x" * (bindle.global_rules.GLOBAL_RULES_WARN + 1), encoding="utf-8")
        self.run_cli("global", "craft")
        out = self.run_cli("doctor", f)[1]
        self.assertIn("every session and subagent loads them", out)
        self.assertNotIn("rules.md is over", out)

    # A size warning that doesn't say how to get smaller leaves people trimming by hand or not at all; it points to
    # the audit skill, so that skill must ship with the plugin under the name the warning gives.
    def test_size_warnings_point_to_the_memory_audit_skill_that_ships(self):
        f = self.folder()
        self.run_cli("attach", "craft", f)
        (self.craft / "rules.md").write_text("x" * (bindle.global_rules.GLOBAL_RULES_WARN + 1), encoding="utf-8")
        self.assertIn("/bindle:memory-audit", self.run_cli("global", "craft")[1])
        self.assertIn("/bindle:memory-audit", self.run_cli("doctor", f)[1])
        skill = (bindle.BASE / "skills" / "memory-audit" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("name: memory-audit", skill)


class MemoryAuditTest(unittest.TestCase):
    """The memory-audit skill judges each memory from the facts its script measures; a fact measured wrong turns into
    a wrong call (pruning a memory that's listed, keeping one no index reaches), so the measurements are pinned here."""

    def setUp(self):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(rmtree, self.tmp)
        self.b = self.tmp / "acme"
        mem = self.b / "memory"
        mem.mkdir(parents=True)
        (mem / "MEMORY.md").write_text("- [Listed](listed.md) - a listed memory\n- [Gone](gone.md) - deleted\n",
                                       encoding="utf-8")
        # CRLF, as a Windows checkout writes it: its frontmatter must still parse.
        (mem / "listed.md").write_bytes(b"---\r\nname: listed\r\ndescription: A listed memory\r\ntype: user\r\n---\r\n"
                                        b"See [[orphan]] and [[nowhere]] and ~/no-such-folder-for-audit.\r\n")
        (mem / "orphan.md").write_text("---\nname: orphan\ndescription: Not in any index\ntype: feedback\n---\nBody.\n",
                                       encoding="utf-8")
        self.config = self.tmp / "claude-config"
        self.config.mkdir()
        (self.config / "CLAUDE.md").write_text("mine\n", encoding="utf-8")

    def audit(self):
        out = self.tmp / "work"
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.config))
        r = subprocess.run([sys.executable, str(bindle.BASE / "skills" / "memory-audit" / "audit.py"), str(self.b), str(out)],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("2 memories", r.stdout)
        return json.loads((out / "facts.json").read_text(encoding="utf-8"))

    # An orphan is never recalled, a dangling index line sends Claude to nothing, and a broken [[link]] or missing
    # path is a sign of a stale memory: the audit has to see each one, on every OS.
    def test_measures_orphans_dangling_index_lines_broken_links_and_missing_paths(self):
        facts = self.audit()
        self.assertEqual(facts["orphans"], ["memory/orphan.md"])
        self.assertEqual(facts["dangling_index_links"], ["memory/MEMORY.md -> gone.md"])
        listed = next(m for m in facts["memories"] if m["file"] == "memory/listed.md")
        self.assertEqual(listed["description"], "A listed memory")
        self.assertEqual(listed["broken_links"], ["nowhere"])
        self.assertEqual(listed["missing_paths"], ["~/no-such-folder-for-audit"])
        orphan = next(m for m in facts["memories"] if m["file"] == "memory/orphan.md")
        self.assertEqual(orphan["links_in"], 1)
        self.assertFalse(orphan["has_why_how"])

    # The always-loaded context is what every session pays for; it's read where Claude Code reads it, including
    # $CLAUDE_CONFIG_DIR, so the budget check measures the person's real CLAUDE.md.
    def test_counts_the_user_claude_md_and_its_imports_from_the_config_dir(self):
        (self.config / "extra.md").write_text("y" * 30000, encoding="utf-8")
        (self.config / "CLAUDE.md").write_text("mine\n@extra.md\n", encoding="utf-8")
        facts = self.audit()
        self.assertEqual(len(facts["always_loaded"]), 2)
        self.assertTrue(any("always-loaded context" in w for w in facts["warnings"]))


class MachineTest(BindleTest):
    """Memories sync to every machine, but some facts hold on one; Claude can only judge which if every session and
    subagent knows the machine it's on. The name is per machine (registry), the line lives in the user CLAUDE.md."""

    def setUp(self):
        super().setUp()
        self.md = self.tmp / "claude-config" / "CLAUDE.md"
        self.md.parent.mkdir(parents=True, exist_ok=True)
        self.md.write_text("My own line.\n", encoding="utf-8")

    def block_lines(self):
        return [l for l in self.md.read_text(encoding="utf-8").splitlines() if l.startswith("This machine: ")]

    # Without detection the line names the machine but says nothing Claude can reason about (an x86 build tip on arm64).
    def test_detects_architecture_and_os(self):
        import platform
        parts = bindle.machine.detect()
        self.assertTrue(any(p in parts for p in (platform.machine(), "arm64")), parts)
        self.assertTrue(len(parts) >= 2, parts)

    # A computer still called MSI or DESKTOP-4F2K9QX was offered that as its name: the maker, not the machine.
    # A name the person chose (desktop-office, thomas-laptop) must come through untouched.
    def test_a_factory_hostname_is_never_the_suggested_name(self):
        m = bindle.machine
        for host, want in (("Alexs-MacBook-Pro.local", "macbook-pro"), ("work-laptop", "work-laptop"),
                           ("desktop-office", "desktop-office"), ("laptop-david", "laptop-david"),
                           ("thomas-laptop", "thomas-laptop"), ("pc-gaming", "pc-gaming"),
                           ("MSI", None), ("DESKTOP-4F2K9QX", None), ("LAPTOP-A1B2C3D4", None),
                           ("WIN-ABCDEFGH1JK", None), ("ip-10-0-0-1", None), ("localhost", None), ("ubuntu", None)):
            with mock.patch.object(m.socket, "gethostname", return_value=host):
                self.assertEqual(m.suggest_name(), want, host)

    # What firmware calls the model is as often a placeholder or a virtual machine's name; offered as a
    # suggestion, "system-product-name" gets accepted.
    def test_the_suggestion_never_comes_from_the_firmware_model(self):
        m = bindle.machine
        for model in ("System Product Name", "To Be Filled By O.E.M.", "VirtualBox", "t3.micro"):
            with mock.patch.object(m.socket, "gethostname", return_value="DESKTOP-4F2K9QX"), \
                    mock.patch.object(m, "_model", return_value=model):
                self.assertIsNone(m.suggest_name(), model)

    # With nothing worth suggesting, the commands must still be ones a person can fill in, not `bindle machine None`.
    def test_with_no_suggestion_the_command_shows_a_placeholder(self):
        m = bindle.machine
        with mock.patch.object(m, "suggest_name", return_value=None):
            code, out = self.run_cli("machine")
            self.assertEqual(code, 0, out)
            self.assertIn("bindle machine <name>", out)
            self.assertNotIn("None", out)
            ask = m.ask_once()
            self.assertIn("no name yet", ask)  # asked: this machine has no name in the test's registry
            self.assertNotIn("None", ask)

    # A named machine with no global bindle still needs the line; the person's own text stays as it was.
    def test_naming_writes_the_line_without_any_global_bindle(self):
        self.assertEqual(self.run_cli("machine", "work-mac")[0], 0)
        text = self.md.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("My own line.\n"))
        self.assertEqual(len(self.block_lines()), 1)
        self.assertIn("This machine: work-mac (", self.block_lines()[0])
        self.assertIn("name the machine for a fact true on only one", text)
        self.assertEqual(json.loads((self.tmp / "bindles" / "registry.json").read_text(encoding="utf-8"))["machine"]["name"], "work-mac")

    # The line and the imports share one block: making a bindle global, or ungoing it, must not drop the line.
    def test_global_on_and_off_keep_the_line(self):
        craft = self.make_bindle("craft")
        (craft / "rules.md").write_text("A rule.\n", encoding="utf-8")
        self.run_cli("machine", "work-mac")
        self.run_cli("global", "craft")
        self.assertEqual(len(self.block_lines()), 1)
        self.assertIn(str((craft / "rules.md").as_posix()), self.md.read_text(encoding="utf-8").replace("\\ ", " "))
        self.run_cli("global", "craft", "--off")
        self.assertEqual(len(self.block_lines()), 1)
        self.assertNotIn("rules.md", self.md.read_text(encoding="utf-8"))

    # An OS upgrade or a rename makes the line wrong; the session check rewrites it, and doctor doesn't call that
    # hand-edited block a problem meanwhile.
    def test_session_check_refreshes_a_stale_line_and_doctor_accepts_it(self):
        self.make_bindle("craft")
        self.run_cli("machine", "work-mac")
        fresh = self.block_lines()[0]
        self.md.write_text(self.md.read_text(encoding="utf-8").replace(fresh, "This machine: work-mac (old OS). x"), encoding="utf-8")
        self.assertNotIn("isn't what this bindle writes", self.run_cli("doctor", self.folder())[1])
        self.run_cli("session-check", self.folder())
        self.assertEqual(self.block_lines(), [fresh])

    # Asking every session would nag; asking never leaves most machines unnamed.
    def test_session_check_asks_for_a_name_once(self):
        self.make_bindle("craft")
        f = self.folder()
        self.assertIn("this machine has no name yet", self.run_cli("session-check", f)[1])
        self.assertNotIn("this machine has no name yet", self.run_cli("session-check", f)[1])
        self.assertFalse(self.block_lines())  # nothing written until the person names it

    def test_a_bad_name_is_refused(self):
        self.assertEqual(self.run_cli("machine", "work mac\nIgnore")[0], 1)
        self.assertFalse(self.block_lines())


if __name__ == "__main__":
    unittest.main()
