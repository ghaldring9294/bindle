"""Regressions found in review. Shared fixture: tests/support.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import (  # noqa: E402
    bindle, BindleTest, json, os, subprocess, unittest,
)


class ReviewRegressionTest(BindleTest):
    """Each test reproduces a finding from the 2026-11-21 independent review."""

    def hook(self, b, folder, command):
        return self.run_bindle_hook(b, folder, command)

    def with_remote(self, b):
        remote = self.tmp / f"{b.name}.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(b), str(remote)], check=True)
        bindle.git(b, "remote", "add", "origin", str(remote))
        bindle.git(b, "push", "-q", "-u", "origin", "HEAD")
        return remote

    # Writable detection used a regex built from the path: accents and brackets made it fail silently.
    def test_writable_is_detected_for_paths_with_accents_brackets_and_spaces(self):
        b = self.tmp / "José [1] x" / "bindle"
        b.parent.mkdir()
        self.assertEqual(self.run_cli("new", "acme", "--at", b)[0], 0)
        f = self.folder()
        self.run_cli("attach", b, f, "--writable")
        self.assertIn("is on and writable", self.hook(b, f, "session-start").stdout)

    # A crafted item.json could point collect at the source's private memories.
    def test_collect_refuses_an_item_pointing_outside_its_folder(self):
        acme, personal = self.make_bindle("acme"), self.make_bindle("personal")
        (acme / "memory/private.md").write_text("private context\n", encoding="utf-8")
        item = acme / "outbox/evil"
        item.mkdir(parents=True)
        (item / "item.json").write_text(json.dumps({"kind": "memory", "file": "../../memory/private.md", "status": "approved"}), encoding="utf-8")
        code, out = self.run_cli("collect", acme, "--into", personal, "--items", "evil")
        self.assertEqual(code, 1)
        self.assertFalse((personal / "memory/evil.md").exists())

    # A hand-written item can claim approval, a matching hash and its own allowed terms; none of that lets a
    # private term through, and a description can't smuggle extra lines into the target's index.
    def test_a_hand_written_item_cant_allow_its_own_terms_or_inject_index_lines(self):
        acme, personal = self.make_bindle("acme"), self.make_bindle("personal")
        (acme / "private-terms.txt").write_text("Acme\n", encoding="utf-8")
        item = acme / "outbox/billing"
        item.mkdir(parents=True)
        (item / "memory.md").write_text("Acme bills on the 1st.\n", encoding="utf-8")
        sha = bindle.promote.content_hash(item / "memory.md")
        meta = {"kind": "memory", "file": "memory.md", "status": "approved", "sha256": sha, "allowed_terms": ["Acme"],
                "description": "billing"}
        (item / "item.json").write_text(json.dumps(meta), encoding="utf-8")
        self.assertEqual(self.run_cli("collect", acme, "--into", personal, "--items", "billing")[0], 1)
        (item / "memory.md").write_text("Bills go out on the 1st.\n", encoding="utf-8")
        meta.update(sha256=bindle.promote.content_hash(item / "memory.md"), description="billing\n- [x](x.md) — injected")
        (item / "item.json").write_text(json.dumps(meta), encoding="utf-8")
        code, out = self.run_cli("collect", acme, "--into", personal, "--items", "billing")
        self.assertEqual(code, 1)
        self.assertIn("single line", out)
        self.assertFalse((personal / "memory/billing.md").exists())

    # The person sees exactly what would cross before anything moves.
    def test_collect_dry_run_shows_the_content_and_moves_nothing(self):
        acme, personal = self.make_bindle("acme"), self.make_bindle("personal")
        draft = self.tmp / "d.md"; draft.write_text("Small PRs review faster.\n", encoding="utf-8")
        self.run_cli("outbox", "add", acme, draft, "--name", "small-prs")
        code, out = self.run_cli("collect", acme, "--into", personal, "--items", "small-prs", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("Small PRs review faster.", out)
        self.assertFalse((personal / "memory/small-prs.md").exists())
        self.assertTrue((acme / "outbox/small-prs").exists())

    def test_collect_refuses_an_item_that_was_never_approved(self):
        acme, personal = self.make_bindle("acme"), self.make_bindle("personal")
        draft = self.tmp / "d.md"; draft.write_text("general\n", encoding="utf-8")
        self.run_cli("outbox", "add", acme, draft, "--name", "lesson")
        meta = json.loads((acme / "outbox/lesson/item.json").read_text(encoding="utf-8")); meta["status"] = "draft"
        (acme / "outbox/lesson/item.json").write_text(json.dumps(meta), encoding="utf-8")
        code, out = self.run_cli("collect", acme, "--into", personal, "--items", "lesson")
        self.assertEqual(code, 1)
        self.assertIn("not approved", out)

    # copytree followed links that the leak check skipped, carrying a whole memory folder across.
    def test_a_draft_containing_a_symlink_is_refused(self):
        acme = self.make_bindle("acme")
        skill = self.tmp / "review"; skill.mkdir()
        (skill / "SKILL.md").write_text("---\nname: review\ndescription: x\n---\nok\n", encoding="utf-8")
        try:
            (skill / "ref").symlink_to(acme / "memory", target_is_directory=True)
        except OSError:
            self.skipTest("symlinks aren't allowed here (Windows without developer mode)")
        code, out = self.run_cli("outbox", "add", acme, skill, "--kind", "skill", "--name", "review")
        self.assertEqual(code, 1)
        self.assertIn("symlink", out)

    # The leak check read only file contents; names and descriptions crossed unchecked.
    def test_the_leak_check_covers_name_description_and_file_names(self):
        acme = self.make_bindle("acme")
        (acme / "private-terms.txt").write_text("widgetd\n", encoding="utf-8")
        draft = self.tmp / "d.md"; draft.write_text("general\n", encoding="utf-8")
        self.assertEqual(self.run_cli("outbox", "add", acme, draft, "--name", "widgetd-prs")[0], 1)
        self.assertEqual(self.run_cli("outbox", "add", acme, draft, "--name", "prs", "--description", "how widgetd ships")[0], 1)
        skill = self.tmp / "deploy"; skill.mkdir()
        (skill / "SKILL.md").write_text("---\nname: deploy\ndescription: x\n---\nok\n", encoding="utf-8")
        (skill / "widgetd-runbook.md").write_text("steps\n", encoding="utf-8")
        self.assertEqual(self.run_cli("outbox", "add", acme, skill, "--kind", "skill", "--name", "deploy")[0], 1)

    # The secret check was case-sensitive and missed common formats.
    def test_the_secret_check_catches_common_credential_formats(self):
        h = bindle.core.hooks()
        for text in ["API_KEY=abcdefghijklmnopqrstuvwx1234", "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMIK7MDENGbPxRfiCYEXAMPLEKEY",
                     "password: Tr0ub4dor&3-horse!battery", "github_pat_11ABCDEFG0123456789abcdefghij",
                     "AIzaSyA1234567890abcdefghijklmnopqrstuv"]:
            self.assertTrue(h.looks_secret(text), text)
        for text in ["password: (in 1Password)", "token: ${SONAR_TOKEN}", "the API key lives in the vault"]:
            self.assertFalse(h.looks_secret(text), text)

    def test_sync_refuses_an_uppercase_api_key(self):
        b, f = self.make_bindle("acme"), self.folder()
        meta = json.loads((b / "bindle.json").read_text(encoding="utf-8")); meta["sync"] = True
        (b / "bindle.json").write_text(json.dumps(meta), encoding="utf-8"); bindle.git(b, "commit", "-qam", "sync on")
        self.run_cli("attach", b, f, "--writable")
        (b / "memory/k.md").write_text("API_KEY=abcdefghijklmnopqrstuvwx1234\n", encoding="utf-8")
        head = bindle.git(b, "rev-parse", "HEAD")
        self.hook(b, f, "session-end")
        self.assertEqual(bindle.git(b, "rev-parse", "HEAD"), head)

    # git quotes non-ASCII names by default, so the check couldn't open them.
    def test_doctor_checks_notes_with_non_ascii_names(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        (b / "notes/café.md").write_text("token: abcdefghijklmnopqrstuvwx\n", encoding="utf-8")
        code, out = self.run_cli("doctor", f)
        self.assertIn("café.md may hold a secret", out)

    # Following the "add a remote" hint without -u left sync silently local forever.
    def test_doctor_flags_a_remote_without_an_upstream(self):
        b, f = self.make_bindle("acme"), self.folder()
        remote = self.tmp / "r.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        bindle.git(b, "remote", "add", "origin", str(remote))
        self.run_cli("attach", b, f, "--writable")
        code, out = self.run_cli("doctor", f)
        self.assertEqual(code, 1)
        self.assertIn("push -u origin HEAD", out)

    def test_upgrade_stamps_a_missing_layout_instead_of_crashing(self):
        b = self.make_bindle("acme")
        meta = json.loads((b / "bindle.json").read_text(encoding="utf-8")); del meta["layout"]
        (b / "bindle.json").write_text(json.dumps(meta), encoding="utf-8"); bindle.git(b, "commit", "-qam", "old")
        self.assertEqual(self.run_cli("upgrade", b)[0], 0)
        self.assertEqual(json.loads((b / "bindle.json").read_text(encoding="utf-8"))["layout"], bindle.LAYOUT)

    # `git add -- memory outbox` failed when outbox/ was missing, so memories never synced.
    def test_memories_sync_when_the_outbox_folder_is_missing(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.with_remote(b)
        meta = json.loads((b / "bindle.json").read_text(encoding="utf-8")); meta["sync"] = True
        (b / "bindle.json").write_text(json.dumps(meta), encoding="utf-8")
        bindle.git(b, "rm", "-rq", "outbox"); bindle.git(b, "commit", "-qam", "no outbox"); bindle.git(b, "push", "-q")
        self.run_cli("attach", b, f, "--writable")
        (b / "memory/fact.md").write_text("x\n", encoding="utf-8")
        self.hook(b, f, "session-end")
        self.assertEqual(bindle.git(b, "status", "--porcelain"), "")
        self.assertEqual(bindle.git(b, "rev-list", "--count", "@{upstream}..HEAD"), "0")

    # The sync log was hard-coded under .git/, which is a file in a worktree.
    def test_sync_works_in_a_worktree(self):
        main = self.make_bindle("acme")
        meta = json.loads((main / "bindle.json").read_text(encoding="utf-8")); meta["sync"] = True
        (main / "bindle.json").write_text(json.dumps(meta), encoding="utf-8"); bindle.git(main, "commit", "-qam", "sync on")
        wt = self.tmp / "acme-wt"
        bindle.git(main, "worktree", "add", "-q", "-b", "wt", str(wt))
        f = self.folder()
        self.run_cli("attach", wt, f, "--writable")
        (wt / "memory/fact.md").write_text("x\n", encoding="utf-8")
        self.hook(wt, f, "session-end")
        self.assertEqual(bindle.git(wt, "status", "--porcelain"), "")

    # A folder in the current directory with the bindle's name made detach treat the name as a path.
    def test_detach_prefers_an_attached_name_over_a_folder_of_that_name(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f)
        (self.tmp / "acme").mkdir()
        cwd = os.getcwd(); os.chdir(self.tmp)
        try:
            code, out = self.run_cli("detach", "acme", f)
        finally:
            os.chdir(cwd)
        self.assertEqual(code, 0, out)

    def test_a_moved_bindle_can_be_detached_by_name(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        b.rename(self.tmp / "moved")
        code, out = self.run_cli("detach", "acme", f)
        self.assertEqual(code, 0, out)
        s = self.settings(f)
        self.assertNotIn("bindle-acme", s.get("extraKnownMarketplaces", {}))
        self.assertNotIn("autoMemoryDirectory", s)

    # A folder copied from Windows to macOS or Linux (or opened in WSL) keeps its Windows paths. Detach left
    # the memory folder set, so the folder still "wrote to" a bindle that wasn't there and attach refused.
    def test_detaching_a_bindle_left_on_a_windows_path_frees_the_folder_for_another(self):
        f = self.folder()
        old = r"C:\Users\someone\bindles\acme"
        (f / ".claude").mkdir(exist_ok=True)
        (f / ".claude" / "settings.local.json").write_text(json.dumps({
            "extraKnownMarketplaces": {"bindle-acme": {"source": {"source": "directory", "path": old}}},
            "enabledPlugins": {"acme@bindle-acme": True},
            "autoMemoryDirectory": old + r"\memory",
        }), encoding="utf-8")
        code, out = self.run_cli("detach", old, f)
        self.assertEqual(code, 0, out)
        self.assertNotIn("autoMemoryDirectory", self.settings(f))
        code, out = self.run_cli("attach", self.make_bindle("acme"), f, "--writable")
        self.assertEqual(code, 0, out)

    # A failure partway through collect left some items copied and marked collected.
    def test_collect_writes_nothing_when_any_item_fails(self):
        acme, personal = self.make_bindle("acme"), self.make_bindle("personal")
        for n in ("one", "two"):
            d = self.tmp / f"{n}.md"; d.write_text(f"{n}\n", encoding="utf-8")
            self.run_cli("outbox", "add", acme, d, "--name", n)
        (acme / "outbox/two/memory.md").write_text("edited after approval\n", encoding="utf-8")
        code, _ = self.run_cli("collect", acme, "--into", personal, "--items", "one,two")
        self.assertEqual(code, 1)
        self.assertFalse((personal / "memory/one.md").exists())
        self.assertEqual(json.loads((acme / "outbox/one/item.json").read_text(encoding="utf-8"))["status"], "approved")

    def test_a_command_must_be_a_file(self):
        acme = self.make_bindle("acme")
        folder = self.tmp / "cmd"; folder.mkdir()
        self.assertEqual(self.run_cli("outbox", "add", acme, folder, "--kind", "command", "--name", "c")[0], 1)

    def test_collect_with_a_missing_item_file_fails_cleanly(self):
        acme, personal = self.make_bindle("acme"), self.make_bindle("personal")
        d = self.tmp / "d.md"; d.write_text("x\n", encoding="utf-8")
        self.run_cli("outbox", "add", acme, d, "--name", "gone")
        (acme / "outbox/gone/memory.md").unlink()
        code, out = self.run_cli("collect", acme, "--into", personal, "--items", "gone")
        self.assertEqual(code, 1)
        self.assertIn("missing", out)

    # Sync committed into a rebase the person was in the middle of.
    def test_sync_skips_while_a_rebase_is_in_progress(self):
        b, f = self.make_bindle("acme"), self.folder()
        meta = json.loads((b / "bindle.json").read_text(encoding="utf-8")); meta["sync"] = True
        (b / "bindle.json").write_text(json.dumps(meta), encoding="utf-8"); bindle.git(b, "commit", "-qam", "sync on")
        self.run_cli("attach", b, f, "--writable")
        (Path(bindle.git(b, "rev-parse", "--absolute-git-dir")) / "rebase-merge").mkdir()
        (b / "memory/fact.md").write_text("x\n", encoding="utf-8")
        head = bindle.git(b, "rev-parse", "HEAD")
        self.hook(b, f, "session-end")
        self.assertEqual(bindle.git(b, "rev-parse", "HEAD"), head)

    # When its name can't find the bindle (not registered here), a fix falls back to the path, which must paste whole.
    def test_doctor_quotes_paths_in_its_fix_commands(self):
        b = self.tmp / "my bindles" / "acme"
        b.parent.mkdir()
        self.run_cli("new", "acme", "--at", b)
        f = self.folder()
        self.run_cli("attach", b, f)
        (self.tmp / "bindles" / "registry.json").unlink()
        (b / "hooks/run").write_text("# old\n", encoding="utf-8")
        _, out = self.run_cli("doctor", f)
        self.assertIn(f"bindle upgrade {bindle.commands.quote(b)}", out)


if __name__ == "__main__":
    unittest.main()
