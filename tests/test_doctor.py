"""bindle doctor. Shared fixture: tests/support.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import (  # noqa: E402
    bindle, BindleTest, json, unittest,
)


class DoctorTest(BindleTest):
    def test_reports_which_bindles_are_on_and_which_is_writable(self):
        acme, personal, f = self.make_bindle("acme"), self.make_bindle("personal"), self.folder()
        self.run_cli("attach", acme, f, "--writable")
        self.run_cli("attach", personal, f)
        code, out = self.run_cli("doctor", f)
        self.assertEqual(code, 0, out)
        self.assertIn("acme: on, writable", out)
        self.assertIn("personal: on, read-only, sync off", out)

    def test_flags_a_hook_that_drifted_from_the_template(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f)
        with open(b / "hooks/run", "a", encoding="utf-8") as h:
            h.write("# local edit\n")
        code, out = self.run_cli("doctor", f)
        self.assertEqual(code, 1)
        self.assertIn("hooks/run differs", out)
        self.assertIn("bindle upgrade acme", out)  # by name: attach registered it
        self.assertNotIn("&& git -C", out)

    # Where a bindle is read-only its index reaches the session through the hook, and past the cap the rest is
    # silently lost; the problem says how to shrink it, including the audit that finds what can go.
    def test_flags_a_read_only_memory_index_too_long_for_the_hook_and_points_to_the_audit(self):
        acme, personal, f = self.make_bindle("acme"), self.make_bindle("personal"), self.folder()
        self.run_cli("attach", acme, f, "--writable")
        self.run_cli("attach", personal, f)
        (personal / "memory" / "MEMORY.md").write_text("- x\n" * bindle.core.HOOK_OUTPUT_LIMIT, encoding="utf-8")
        code, out = self.run_cli("doctor", f)
        self.assertEqual(code, 1)
        self.assertIn("MEMORY.md is too long", out)
        self.assertIn("/bindle:memory-audit", out)

    # Unsaved memories are the main way work gets lost between machines.
    def test_reports_uncommitted_memories_and_a_missing_remote(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        (b / "memory" / "fact.md").write_text("x", encoding="utf-8")
        _, out = self.run_cli("doctor", f)
        self.assertIn("1 uncommitted change(s)", out)
        self.assertIn("no remote", out)

    # attach stores the bindle's absolute path, so moving the bindle silently breaks the folder;
    # doctor must say so instead of reporting nothing attached.
    def test_flags_a_bindle_that_moved_after_attaching(self):
        b, f = self.make_bindle("personal"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        b.rename(self.tmp / "moved")
        code, out = self.run_cli("doctor", f)
        self.assertEqual(code, 1)
        self.assertIn("bindle-personal: was on, but nothing is at", out)
        self.assertIn("attach it from its new path", out)
        self.assertIn("bindle detach bindle-personal", out)
        self.assertIn("doesn't exist", out)
        self.assertNotIn("No bindles attached", out)

    # With the writable bindle's memory folder deleted, memories have nowhere to go and nothing else says so.
    def test_flags_a_writable_bindle_whose_memory_folder_is_missing(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        for p in (b / "memory").iterdir():
            p.unlink()
        (b / "memory").rmdir()
        code, out = self.run_cli("doctor", f)
        self.assertEqual(code, 1, out)
        self.assertIn("which doesn't exist", out)

    # A problem with no command beside it leaves the person to work out the settings file themselves.
    def test_a_memory_folder_that_is_gone_comes_with_both_ways_out(self):
        f = self.folder()
        (f / ".claude").mkdir()
        gone = str(self.tmp / "deleted" / "memory")
        (f / ".claude" / "settings.local.json").write_text(json.dumps({"autoMemoryDirectory": gone}), encoding="utf-8")
        code, out = self.run_cli("doctor", f)
        self.assertEqual(code, 1)
        self.assertIn("doesn't exist", out)
        self.assertIn("--writable", out)
        self.assertIn("bindle detach", out)

    # Without terms, promotion's leak check passes everything, so a new domain bindle should say so.
    def test_warns_when_the_writable_bindle_has_no_private_terms(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        code, out = self.run_cli("doctor", f)
        self.assertEqual(code, 0, out)  # a warning, not a problem: a personal bindle may have nothing private
        self.assertIn("private-terms.txt lists no terms", out)
        with open(b / "private-terms.txt", "a", encoding="utf-8") as t:
            t.write("Acme\n")
        self.assertNotIn("private-terms.txt lists no terms", self.run_cli("doctor", f)[1])

    # Promotion leaves from the writable bindle, so a read-only one without terms isn't worth a warning.
    def test_no_terms_warning_for_a_read_only_bindle(self):
        b, f = self.make_bindle("craft"), self.folder()
        self.run_cli("attach", b, f)
        self.assertNotIn("private-terms.txt", self.run_cli("doctor", f)[1])

    # A half-done hand rename leaves the three names disagreeing; attach and detach then fail confusingly.
    def test_flags_names_that_disagree(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f)
        self.assertNotIn("make the names agree", self.run_cli("doctor", f)[1])
        plugin = b / ".claude-plugin/plugin.json"
        plugin.write_text(plugin.read_text(encoding="utf-8").replace('"acme"', '"acme2"'), encoding="utf-8")
        code, out = self.run_cli("doctor", f)
        self.assertEqual(code, 1)
        self.assertIn("plugin.json has name 'acme2'", out)

    def test_an_empty_folder_has_nothing_attached(self):
        _, out = self.run_cli("doctor", self.folder())
        self.assertIn("No bindles attached", out)
        self.assertIn("default folder", out)


class NewerFilesTest(BindleTest):
    """A bindle upgraded on another machine by a newer bindle looks "drifted" to an older copy here; upgrading
    from here would put the old hooks back, and sync would spread the downgrade to every machine."""

    def test_an_older_bindle_refuses_to_upgrade_and_says_to_pull_instead(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        meta = json.loads((b / "bindle.json").read_text(encoding="utf-8")); meta["bindle_version"] = "99.0.0"
        (b / "bindle.json").write_text(json.dumps(meta), encoding="utf-8")
        with open(b / "hooks/run", "a", encoding="utf-8") as fh:
            fh.write("# from bindle 99\n")
        newer = (b / "hooks/run").read_text(encoding="utf-8")
        code, out = self.run_cli("doctor", f)
        self.assertIn("newer than this copy", out)
        self.assertNotIn("bindle upgrade acme", out)
        other = self.make_bindle("zeta")  # sorts after acme: a skip mustn't stop the rest
        with open(other / "hooks/run", "a", encoding="utf-8") as fh:
            fh.write("# drifted\n")
        code, out = self.run_cli("upgrade", "--all")
        self.assertNotEqual(code, 0)  # skipping is reported, not silent
        self.assertEqual((b / "hooks/run").read_text(encoding="utf-8"), newer)
        self.assertEqual((other / "hooks/run").read_bytes(), (bindle.TEMPLATE / "hooks/run").read_bytes())
        self.assertIn("were upgraded by a newer bindle elsewhere", self.run_cli("session-check", f)[1])

    def test_upgrade_records_the_version_that_wrote_the_files(self):
        b = self.make_bindle("acme")
        with open(b / "hooks/run", "a", encoding="utf-8") as fh:
            fh.write("# drifted\n")
        self.run_cli("upgrade", b)
        self.assertEqual(json.loads((b / "bindle.json").read_text(encoding="utf-8"))["bindle_version"], bindle.core.FILES_VERSION)


if __name__ == "__main__":
    unittest.main()
