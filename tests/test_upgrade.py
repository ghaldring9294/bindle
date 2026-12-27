"""bindle upgrade. Shared fixture: tests/support.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import (  # noqa: E402
    bindle, BindleTest, json, mock, os, subprocess, unittest,
)


class UpgradeTest(BindleTest):
    """Base updates reach existing bindles only through upgrade, since each bindle carries its own copies."""

    # main holds changes that aren't released yet, and a copy running them still carries the last release's number.
    # Stamped with that number, a bindle it upgraded looks old to the release itself on another machine, which
    # puts the old files back; the two machines then undo each other at every sync.
    def test_a_copy_with_unreleased_changes_stamps_past_its_release(self):
        core = bindle.core
        major, minor, patch = core.version_tuple(core.VERSION)
        base = self.tmp / "copy"
        base.mkdir()
        with mock.patch.object(core, "BASE", base):
            self.assertEqual(core.files_version(), core.VERSION)  # no changelog: a release
            for unreleased, expected in (("- **A change.**\n\n", f"{major}.{minor}.{patch + 1}"), ("\n", core.VERSION)):
                (base / "CHANGELOG.md").write_text(f"# Changelog\n\n## Unreleased\n\n{unreleased}## {core.VERSION} (2026-01-01)\n\n- x\n",
                                                   encoding="utf-8")
                self.assertEqual(core.files_version(), expected)
        b = self.make_bindle("acme")
        self.assertEqual(json.loads((b / "bindle.json").read_text(encoding="utf-8"))["bindle_version"], core.FILES_VERSION)
        self.assertFalse(core.from_newer_bindle(core.load_bindle(b)))  # its own stamp is never "newer"

    def test_brings_a_drifted_or_old_bindle_up_to_date_and_commits(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f)
        (b / "hooks/run").write_text("# old\n", encoding="utf-8")
        (b / "hooks/lib.sh").write_text("# obsolete\n", encoding="utf-8")
        (b / "AGENTS.md").unlink()  # made before AGENTS.md existed: never in its history
        bindle.git(b, "add", "-A")
        bindle.git(b, "commit", "-q", "--amend", "-m", "an old bindle")
        self.assertEqual(bindle.git(b, "rev-list", "--count", "HEAD"), "1")
        self.assertEqual(self.run_cli("upgrade", b)[0], 0)
        self.assertEqual((b / "hooks/run").read_bytes(), (bindle.TEMPLATE / "hooks/run").read_bytes())
        self.assertFalse((b / "hooks/lib.sh").exists())
        self.assertIn("acme bindle", (b / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertEqual(bindle.git(b, "status", "--porcelain"), "")
        self.assertEqual(self.run_cli("doctor", f)[0], 0)

    # Upgrade owns only its files; a person's own edits must stay theirs.
    def test_never_overwrites_or_commits_the_bindles_own_files(self):
        b = self.make_bindle("acme")
        (b / "README.md").write_text("my readme\n", encoding="utf-8")
        (b / "memory/fact.md").write_text("unsaved\n", encoding="utf-8")
        (b / "hooks/run").write_text("# old\n", encoding="utf-8")
        self.run_cli("upgrade", b)
        self.assertEqual((b / "README.md").read_text(encoding="utf-8"), "my readme\n")
        status = bindle.git(b, "status", "--porcelain")
        self.assertIn("README.md", status)
        self.assertIn("memory/fact.md", status)
        self.assertNotIn("hooks/run", status)

    def test_dry_run_changes_nothing(self):
        b = self.make_bindle("acme")
        (b / "hooks/run").write_text("# old\n", encoding="utf-8")
        code, out = self.run_cli("upgrade", b, "--dry-run")
        self.assertIn("update hooks/run", out)
        self.assertEqual((b / "hooks/run").read_text(encoding="utf-8"), "# old\n")

    def test_an_up_to_date_bindle_gets_no_commit(self):
        b = self.make_bindle("acme")
        head = bindle.git(b, "rev-parse", "HEAD")
        _, out = self.run_cli("upgrade", b)
        self.assertIn("up to date", out)
        self.assertEqual(bindle.git(b, "rev-parse", "HEAD"), head)

    def test_refuses_a_bindle_from_a_newer_version(self):
        b = self.make_bindle("acme")
        meta = json.loads((b / "bindle.json").read_text(encoding="utf-8"))
        meta["layout"] = bindle.LAYOUT + 1
        (b / "bindle.json").write_text(json.dumps(meta), encoding="utf-8")
        code, out = self.run_cli("upgrade", b)
        self.assertEqual(code, 1)
        self.assertIn("Run bindle update", out)

    # The fix for a bindle with a remote includes the push, so the other machines get it too.
    def test_doctor_offers_a_copy_paste_fix_that_pushes(self):
        b, f = self.make_bindle("craft"), self.folder()
        remote = self.tmp / "craft.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(b), str(remote)], check=True)
        bindle.git(b, "remote", "add", "origin", str(remote)); bindle.git(b, "fetch", "-q", "origin")
        bindle.git(b, "branch", "-q", "-u", "origin/" + bindle.git(b, "rev-parse", "--abbrev-ref", "HEAD"))
        self.run_cli("attach", b, f)
        (b / "hooks/run").write_text("# old\n", encoding="utf-8")
        (b / "hooks/hooks.json").write_text("{}\n", encoding="utf-8")
        _, out = self.run_cli("doctor", f)
        self.assertIn(f"bindle upgrade craft && git -C {bindle.commands.quote(b)} push", out)
        self.assertEqual(out.count("bindle upgrade craft"), 1)

    def test_upgrades_every_bindle_attached_to_the_current_folder(self):
        acme, personal, f = self.make_bindle("acme"), self.make_bindle("personal"), self.folder()
        self.run_cli("attach", acme, f, "--writable")
        self.run_cli("attach", personal, f)
        for b in (acme, personal):
            (b / "hooks/run").write_text("# old\n", encoding="utf-8")
        cwd = os.getcwd()
        os.chdir(f)
        try:
            self.run_cli("upgrade")
        finally:
            os.chdir(cwd)
        for b in (acme, personal):
            self.assertEqual((b / "hooks/run").read_bytes(), (bindle.TEMPLATE / "hooks/run").read_bytes())


    # One bindle last laid out by a newer bindle stopped `update` for every bindle, before the Claude Code side
    # was refreshed; like one whose files are from a newer bindle, it is skipped and the rest go on.
    def test_a_bindle_with_a_newer_layout_is_skipped_and_the_rest_are_upgraded(self):
        newer, drifted = self.make_bindle("aaa"), self.make_bindle("zzz")
        meta = json.loads((newer / "bindle.json").read_text(encoding="utf-8"))
        (newer / "bindle.json").write_text(json.dumps({**meta, "layout": bindle.core.LAYOUT + 1}), encoding="utf-8")
        with open(drifted / "hooks/run", "a", encoding="utf-8") as fh:
            fh.write("# drifted\n")
        code, out = self.run_cli("upgrade", "--all")
        self.assertEqual(code, 1, out)
        self.assertIn("aaa: skipped", out)
        self.assertEqual((drifted / "hooks/run").read_bytes(), (bindle.TEMPLATE / "hooks/run").read_bytes())
        self.assertNotEqual(self.run_cli("upgrade", newer)[0], 0)  # asked for by name, it still refuses


class UpgradeKeepsDeletionsTest(BindleTest):
    # Someone who deleted rules.md or a README they didn't want shouldn't find it back after every upgrade.
    def test_a_template_file_deleted_on_purpose_stays_deleted(self):
        b = self.make_bindle("acme")
        (b / "rules.md").unlink()
        bindle.git(b, "commit", "-qam", "no rules here")
        with open(b / "hooks/run", "a", encoding="utf-8") as fh:
            fh.write("# drifted\n")
        self.run_cli("upgrade", b)
        self.assertFalse((b / "rules.md").exists())


class UpgradeAllTest(BindleTest):
    # With several bindles, upgrading each by path after every bindle release is the chore the registry removes.
    def test_all_upgrades_home_and_registered_bindles(self):
        self.run_cli("new", "craft", "--at", self.tmp / "bindles" / "craft")
        self.run_cli("new", "acme", "--at", self.tmp / "acme" / ".bindle")
        for root in (self.tmp / "bindles" / "craft", self.tmp / "acme" / ".bindle"):
            with open(root / "hooks/run", "a", encoding="utf-8") as h:
                h.write("# stale\n")
        code, out = self.run_cli("upgrade", "--all")
        self.assertEqual(code, 0, out)
        for root in (self.tmp / "bindles" / "craft", self.tmp / "acme" / ".bindle"):
            self.assertNotIn("# stale", (root / "hooks/run").read_text(encoding="utf-8"))

    def test_all_and_a_path_together_is_refused(self):
        self.assertEqual(self.run_cli("upgrade", "--all", self.tmp)[0], 1)


if __name__ == "__main__":
    unittest.main()
