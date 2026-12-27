"""Folders: new, attach, detach, list, notes, rules, repos, locks, trust. Shared fixture: tests/support.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import (  # noqa: E402
    bindle, BindleTest, json, mock, os, rmtree, shutil, subprocess, unittest,
)


class NewTest(BindleTest):
    def test_scaffolds_a_plugin_shaped_bindle_named_throughout(self):
        b = self.make_bindle("acme")
        self.assertEqual(json.loads((b / "bindle.json").read_text(encoding="utf-8")), {"name": "acme", "layout": 1, "sync": False, "audience": "private", "writes": "implicit",
                                                                   "bindle_version": bindle.core.FILES_VERSION})
        self.assertEqual(json.loads((b / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["name"], "acme")
        self.assertEqual(json.loads((b / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))["name"], "bindle-acme")
        for d in ["memory", "notes", "projects", "skills", "commands", "agents"]:
            self.assertTrue((b / d).is_dir(), d)
        self.assertNotIn("{{name}}", "".join(p.read_text(encoding="utf-8") for p in b.rglob("*") if p.is_file() and ".git" not in p.parts))

    # Doctor detects drift by comparing managed files to the template byte for byte; any
    # substitution in them would make every bindle look drifted.
    def test_managed_files_are_byte_identical_to_the_template(self):
        b = self.make_bindle("acme")
        for rel in bindle.MANAGED:
            self.assertEqual((b / rel).read_bytes(), (bindle.TEMPLATE / rel).read_bytes(), rel)
        self.assertTrue(os.access(b / "hooks/run", os.X_OK))

    def test_commits_but_never_sets_a_remote(self):
        b = self.make_bindle("acme")
        self.assertIsNotNone(bindle.git(b, "rev-parse", "HEAD"))
        self.assertEqual(bindle.git(b, "remote"), "")

    def test_refuses_a_bad_name_or_a_non_empty_folder(self):
        self.assertEqual(self.run_cli("new", "Acme Corp", "--at", self.tmp / "x")[0], 1)
        self.make_bindle("acme")
        self.assertEqual(self.run_cli("new", "acme", "--at", self.tmp / "bindle-acme")[0], 1)


class OwnFolderTest(BindleTest):
    # Attaching another bindle to a bindle's own folder (sp read-only in craft, to read real patterns while writing
    # general skills) writes that bindle's paths and name there; the bindle's repo must never commit them.
    def test_a_bindle_ignores_attach_settings_in_its_own_folder(self):
        craft, sp = self.make_bindle("craft"), self.make_bindle("sp")
        self.run_cli("attach", sp, craft)
        # Without the person's global excludes, which may happen to cover it: the bindle's own .gitignore must.
        status = bindle.git(craft, "-c", "core.excludesFile=" + os.devnull, "status", "--porcelain")
        self.assertNotIn(".claude", status or "")


class EnclosingRepoTest(BindleTest):
    """A bindle inside a project repo must never be committable into that repo."""

    def project_repo(self):
        repo = self.folder("project")
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        return repo

    def test_new_inside_a_repo_excludes_the_bindle_locally(self):
        repo = self.project_repo()
        self.assertEqual(self.run_cli("new", "acme", "--at", repo / ".bindle")[0], 0)
        self.assertEqual(bindle.git(repo, "status", "--porcelain"), "")
        self.assertIn("/.bindle/", (repo / ".git/info/exclude").read_text(encoding="utf-8"))
        self.assertFalse((repo / ".gitignore").exists())

    def test_new_outside_a_repo_touches_nothing_else(self):
        self.make_bindle("acme")
        self.assertFalse((self.tmp / ".git").exists())

    def test_doctor_flags_a_bindle_the_repo_would_commit(self):
        repo = self.project_repo()
        self.run_cli("new", "acme", "--at", repo / ".bindle")
        (repo / ".git/info/exclude").write_text("", encoding="utf-8")
        self.run_cli("attach", repo / ".bindle", repo, "--writable")
        code, out = self.run_cli("doctor", repo)
        self.assertEqual(code, 1)
        self.assertIn("not ignored there", out)

    def test_doctor_flags_a_bindle_the_repo_already_tracks(self):
        repo = self.project_repo()
        self.run_cli("new", "acme", "--at", repo / ".bindle")
        (repo / ".git/info/exclude").write_text("", encoding="utf-8")
        rmtree(repo / ".bindle/.git")
        bindle.git(repo, "add", "-A")
        self.run_cli("attach", repo / ".bindle", repo)
        code, out = self.run_cli("doctor", repo)
        self.assertEqual(code, 1)
        self.assertIn("tracked by the repo", out)


class NotesTest(BindleTest):
    def test_scratch_notes_are_ignored_but_their_readme_is_kept(self):
        b = self.make_bindle("acme")
        self.assertIn("notes/scratch/README.md", bindle.git(b, "ls-files"))
        (b / "notes/scratch/dump.txt").write_text("throwaway\n", encoding="utf-8")
        self.assertEqual(bindle.git(b, "status", "--porcelain"), "")

    def test_doctor_flags_a_secret_in_a_note(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        (b / "notes/logins.md").write_text("api_key = abcdefghijklmnopqrstuvwx\n", encoding="utf-8")
        code, out = self.run_cli("doctor", f)
        self.assertEqual(code, 1)
        self.assertIn("notes/logins.md may hold a secret; move it to secure storage", out)

    # Ignored files never leave the machine; flagging them would only be noise.
    def test_doctor_ignores_secrets_in_files_git_ignores(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        (b / "notes/scratch/tmp.md").write_text("token: abcdefghijklmnopqrstuvwx\n", encoding="utf-8")
        self.assertEqual(self.run_cli("doctor", f)[0], 0)

    def test_upgrade_adds_missing_ignore_rules_without_touching_the_bindles_own(self):
        b = self.make_bindle("acme")
        (b / ".gitignore").write_text("*.out\n", encoding="utf-8")
        (b / ".gitattributes").unlink()
        (b / "notes/scratch/README.md").unlink()  # made before these existed: never in its history
        bindle.git(b, "add", "-A"); bindle.git(b, "commit", "-q", "--amend", "-m", "an old bindle")
        self.run_cli("upgrade", b)
        ignore = (b / ".gitignore").read_text(encoding="utf-8")
        self.assertTrue(ignore.startswith("*.out\n"))
        self.assertIn("notes/scratch/*", ignore)
        self.assertIn("merge=union", (b / ".gitattributes").read_text(encoding="utf-8"))
        self.assertTrue((b / "notes/scratch/README.md").exists())
        self.assertEqual(bindle.git(b, "status", "--porcelain"), "")


class AttachTest(BindleTest):
    def test_attach_turns_the_plugin_on_without_making_it_writable(self):
        b, f = self.make_bindle("personal"), self.folder()
        self.assertEqual(self.run_cli("attach", b, f)[0], 0)
        s = self.settings(f)
        self.assertTrue(s["enabledPlugins"]["personal@bindle-personal"])
        self.assertEqual(s["extraKnownMarketplaces"]["bindle-personal"]["source"]["path"], str(b))
        self.assertNotIn("autoMemoryDirectory", s)

    def test_writable_points_auto_memory_at_the_bindle(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        self.assertEqual(self.settings(f)["autoMemoryDirectory"], str(b / "memory"))

    # One writable bindle per folder is what keeps a work session from writing into personal.
    def test_a_second_writable_bindle_is_refused(self):
        acme, personal, f = self.make_bindle("acme"), self.make_bindle("personal"), self.folder()
        self.run_cli("attach", acme, f, "--writable")
        code, out = self.run_cli("attach", personal, f, "--writable")
        self.assertEqual(code, 1)
        self.assertIn("one writable bindle", out)
        self.assertEqual(self.settings(f)["autoMemoryDirectory"], str(acme / "memory"))
        self.assertNotIn("personal@bindle-personal", self.settings(f).get("enabledPlugins", {}))

    # The refusal has to name the way out, or the person is left editing settings by hand.
    def test_the_refusal_names_the_detach_that_clears_the_way(self):
        acme, personal, f = self.make_bindle("acme"), self.make_bindle("personal"), self.folder()
        self.run_cli("attach", acme, f, "--writable")
        code, out = self.run_cli("attach", personal, f, "--writable")
        self.assertEqual(code, 1)
        self.assertIn("bindle detach", out)
        self.assertIn(str(f), out)

    # A memory folder that no longer exists (a deleted bindle, a path from another machine) holds nothing to
    # protect; refusing over it left the folder unable to take any writable bindle.
    def test_a_memory_folder_that_is_gone_does_not_block_a_writable_attach(self):
        acme, f = self.make_bindle("acme"), self.folder()
        (f / ".claude").mkdir()
        gone = str(self.tmp / "deleted" / "memory")
        (f / ".claude" / "settings.local.json").write_text(json.dumps({"autoMemoryDirectory": gone}), encoding="utf-8")
        code, out = self.run_cli("attach", acme, f, "--writable")
        self.assertEqual(code, 0, out)
        self.assertIn(gone, out)  # it says what it replaced
        self.assertEqual(self.settings(f)["autoMemoryDirectory"], str(acme / "memory"))

    # A memory folder the person set themselves is theirs: attach must not take it over, and must say how to.
    def test_a_memory_folder_of_the_persons_own_blocks_until_it_is_detached(self):
        acme, f = self.make_bindle("acme"), self.folder()
        own = self.tmp / "my-memories"
        own.mkdir()
        (f / ".claude").mkdir()
        (f / ".claude" / "settings.local.json").write_text(json.dumps({"autoMemoryDirectory": str(own)}), encoding="utf-8")
        code, out = self.run_cli("attach", acme, f, "--writable")
        self.assertEqual(code, 1)
        self.assertEqual(self.settings(f)["autoMemoryDirectory"], str(own))
        self.assertEqual(self.run_cli("detach", own, f)[0], 0)
        self.assertNotIn("autoMemoryDirectory", self.settings(f))
        self.assertEqual(self.run_cli("attach", acme, f, "--writable")[0], 0)

    def test_another_bindle_can_be_on_beside_the_writable_one(self):
        acme, personal, f = self.make_bindle("acme"), self.make_bindle("personal"), self.folder()
        self.run_cli("attach", acme, f, "--writable")
        self.assertEqual(self.run_cli("attach", personal, f)[0], 0)
        self.assertEqual(set(self.settings(f)["enabledPlugins"]), {"acme@bindle-acme", "personal@bindle-personal"})

    # Typing a bindle's full path on every attach is the friction this removes.
    def test_a_bare_name_finds_the_bindle_in_bindle_home(self):
        self.run_cli("new", "craft", "--at", self.tmp / "bindles" / "craft")
        f = self.folder()
        self.assertEqual(self.run_cli("attach", "craft", f)[0], 0)
        self.assertEqual(self.settings(f)["extraKnownMarketplaces"]["bindle-craft"]["source"]["path"],
                         str(self.tmp / "bindles" / "craft"))

    # A path that exists means what it says, even if a bindle with that name is in the home folder.
    def test_an_existing_path_wins_over_a_name_in_bindle_home(self):
        self.run_cli("new", "craft", "--at", self.tmp / "bindles" / "craft")
        here = self.tmp / "work" / "craft"
        self.run_cli("new", "craft", "--at", here)
        f = self.folder()
        cwd = os.getcwd()
        os.chdir(here.parent)
        try:
            self.assertEqual(self.run_cli("attach", "craft", f)[0], 0)
        finally:
            os.chdir(cwd)
        self.assertEqual(self.settings(f)["extraKnownMarketplaces"]["bindle-craft"]["source"]["path"], str(here))

    def test_an_unknown_name_says_where_it_looked(self):
        code, out = self.run_cli("attach", "nope", self.folder())
        self.assertEqual(code, 1)
        self.assertIn(str(self.tmp / "bindles"), out)
        self.assertIn("BINDLE_HOME", out)

    def test_bindle_home_defaults_to_bindles_in_the_home_folder(self):
        saved = {k: os.environ.get(k) for k in ("BINDLE_HOME", "HOME", "USERPROFILE")}
        os.environ.pop("BINDLE_HOME")
        os.environ["HOME"] = os.environ["USERPROFILE"] = str(self.tmp)  # USERPROFILE is Path.home() on Windows
        try:
            self.assertEqual(bindle.core.bindles_home(), self.tmp / "bindles")
        finally:
            for k, v in saved.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    # detach keeps the marketplace declaration, so a bindle moved after detaching was declared at its old
    # path; attaching from the new path must re-point it, or the install looks in an empty folder.
    def test_attach_after_detach_and_move_uses_the_new_path(self):
        b, f = self.make_bindle("craft"), self.folder()
        self.run_cli("attach", b, f)
        self.run_cli("detach", "craft", f)
        moved = self.tmp / "bindles" / "craft"
        moved.parent.mkdir(exist_ok=True)
        b.rename(moved)
        code, out = self.run_cli("attach", "craft", f)
        self.assertEqual(code, 0, out)
        s = self.settings(f)
        self.assertEqual(s["extraKnownMarketplaces"]["bindle-craft"]["source"]["path"], str(moved))
        self.assertTrue(s["enabledPlugins"]["craft@bindle-craft"])
        self.assertEqual(s["permissions"]["deny"], bindle.core.lock_rules(moved))

    def test_attaching_twice_doesnt_call_claude_again(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f)
        calls = len(self.claude_calls())
        self.run_cli("attach", b, f)
        self.assertEqual(len(self.claude_calls()), calls)

    # Claude Code reads settings.local.json at the repo root, so attaching to a subfolder of a
    # repo would silently configure the whole repo instead.
    @unittest.skipIf(os.name == "nt", "on Windows, Claude Code reads settings in the launch folder, so a subfolder is fine")
    def test_refuses_a_folder_inside_someone_elses_git_repo(self):
        b, repo = self.make_bindle("acme"), self.folder("repo")
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "sub").mkdir()
        code, out = self.run_cli("attach", b, repo / "sub")
        self.assertEqual(code, 1)
        self.assertIn("repo root", out)
        self.assertEqual(self.claude_calls(), [])

    def test_refuses_something_that_isnt_a_bindle(self):
        self.assertEqual(self.run_cli("attach", self.folder("plain"), self.folder())[0], 1)


class LockTest(BindleTest):
    """A read-only bindle must be impossible to edit from a session, not just discouraged."""

    def deny(self, f):
        return self.settings(f).get("permissions", {}).get("deny", [])

    def test_a_read_only_bindle_is_locked_against_edits(self):
        b, f = self.make_bindle("personal"), self.folder()
        self.run_cli("attach", b, f)
        self.assertEqual(self.deny(f), [f"Edit(/{bindle.core.rule_path(b)}/**)"])

    # Memories are written with the Write tool; locking the writable bindle would silently stop them.
    def test_the_writable_bindle_is_never_locked(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f)
        self.run_cli("attach", b, f, "--writable")
        self.assertEqual(self.deny(f), [])

    def test_reattaching_a_writable_bindle_without_the_flag_keeps_it_writable_and_unlocked(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        self.run_cli("attach", b, f)
        self.assertEqual(self.settings(f)["autoMemoryDirectory"], str(b / "memory"))
        self.assertEqual(self.deny(f), [])

    def test_detach_removes_the_lock_and_leaves_other_rules(self):
        b, f = self.make_bindle("personal"), self.folder()
        (f / ".claude").mkdir()
        (f / ".claude/settings.local.json").write_text(json.dumps({"permissions": {"deny": ["Bash(rm -rf:*)"]}}), encoding="utf-8")
        self.run_cli("attach", b, f)
        self.run_cli("detach", "personal", f)
        self.assertEqual(self.deny(f), ["Bash(rm -rf:*)"])

    def test_doctor_flags_an_unlocked_read_only_bindle(self):
        b, f = self.make_bindle("personal"), self.folder()
        self.run_cli("attach", b, f)
        s = self.settings(f)
        del s["permissions"]
        (f / ".claude/settings.local.json").write_text(json.dumps(s), encoding="utf-8")
        code, out = self.run_cli("doctor", f)
        self.assertEqual(code, 1)
        self.assertIn("not locked against edits", out)


class RulesTest(BindleTest):
    """Plugins can't carry a CLAUDE.md, so each bindle's rules reach the session through its own hook."""

    def run_rules(self, b, folder):
        return self.run_bindle_hook(b, folder, "rules").stdout

    def test_rules_load_whether_the_bindle_is_writable_or_read_only(self):
        acme, personal, f = self.make_bindle("acme"), self.make_bindle("personal"), self.folder()
        (acme / "rules.md").write_text("Use Acme's ticket prefix.\n", encoding="utf-8")
        (personal / "rules.md").write_text("Prefer small PRs.\n", encoding="utf-8")
        self.run_cli("attach", acme, f, "--writable")
        self.run_cli("attach", personal, f)
        self.assertIn("Use Acme's ticket prefix.", self.run_rules(acme, f))
        self.assertIn("Follow them as you would CLAUDE.md", self.run_rules(acme, f))
        self.assertIn("Prefer small PRs.", self.run_rules(personal, f))

    # Past the hook cap, Claude Code shows only the first 2,000 characters and the rest is silently lost.
    def test_doctor_flags_rules_too_long_for_the_hook(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        (b / "rules.md").write_text("x" * (bindle.RULES_LIMIT + 1), encoding="utf-8")
        code, out = self.run_cli("doctor", f)
        self.assertEqual(code, 1)
        self.assertIn("rules.md is over", out)


class ReposTest(BindleTest):
    """A session started in a repo reads only that repo's settings, so a domain attach alone leaves it without
    the bindle and writing memories to Claude Code's default folder instead of the domain's."""

    def domain(self):
        d = self.folder("acme-work")
        for name in ("web", "api"):
            (d / name).mkdir()
            subprocess.run(["git", "init", "-q", str(d / name)], check=True)
        (d / "docs").mkdir()  # not a repo
        return d

    # A repo passed over in silence looks like one that was done: the person finds out when memories go missing.
    def test_repos_says_which_repos_it_left_alone_because_they_are_bindles(self):
        b, d = self.make_bindle("acme"), self.domain()
        inner = d / "bindle-globex"
        self.assertEqual(self.run_cli("new", "globex", "--at", inner)[0], 0)
        code, out = self.run_cli("attach", b, d, "--writable", "--repos")
        self.assertEqual(code, 0, out)
        self.assertIn("leaves bindle-globex alone", out)
        self.assertFalse((inner / ".claude" / "settings.local.json").exists())

    def test_attach_repos_makes_the_bindle_writable_in_every_repo(self):
        b, d = self.make_bindle("acme"), self.domain()
        self.assertEqual(self.run_cli("attach", b, d, "--writable", "--repos")[0], 0)
        for f in (d, d / "web", d / "api"):
            self.assertEqual(self.settings(f)["autoMemoryDirectory"], str(b / "memory"), f)
        self.assertFalse((d / "docs" / ".claude").exists())

    # A half-applied attach would leave some repos writing to one bindle and some to another.
    def test_a_writable_conflict_in_one_repo_changes_nothing(self):
        acme, personal, d = self.make_bindle("acme"), self.make_bindle("personal"), self.domain()
        self.run_cli("attach", personal, d / "web", "--writable")
        code, out = self.run_cli("attach", acme, d, "--writable", "--repos")
        self.assertEqual(code, 1)
        self.assertIn("one writable bindle", out)
        self.assertFalse((d / ".claude").exists())
        self.assertFalse((d / "api" / ".claude").exists())

    # The trust warning is about the bindle, not the folder; repeated once per repo it gets skimmed.
    def test_the_trust_warning_shows_once_across_repos(self):
        b, d = self.make_bindle("craft"), self.domain()
        (b / ".mcp.json").write_text("{}\n", encoding="utf-8")
        code, out = self.run_cli("attach", b, d, "--repos")
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("runs code on this machine"), 1, out)

    # Turning a bindle on should be a choice made knowing what it brings: its skills, agents and commands by the
    # names Claude will use, and its servers by name, since a bare ".mcp.json" says nothing about what will run.
    def test_attach_says_what_loads_and_names_its_servers(self):
        b, d = self.make_bindle("craft"), self.domain()
        (b / "skills/tidy").mkdir(parents=True)
        (b / "skills/tidy/SKILL.md").write_text("---\nname: tidy\n---\n", encoding="utf-8")
        (b / "agents").mkdir(exist_ok=True)
        (b / "agents/reviewer.md").write_text("reviewer\n", encoding="utf-8")
        (b / ".mcp.json").write_text('{"mcpServers": {"playwright": {}, "notes": {}}}\n', encoding="utf-8")
        code, out = self.run_cli("attach", b, d)
        self.assertEqual(code, 0, out)
        for expected in ("craft:tidy", "craft:reviewer", "MCP servers notes, playwright", "warning:"):
            self.assertIn(expected, out)

    # A preview that changes something isn't a preview: the folder must be exactly as it was.
    def test_attach_dry_run_changes_nothing(self):
        b, d = self.make_bindle("craft"), self.domain()
        code, out = self.run_cli("attach", b, d, "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("would load", out)
        self.assertFalse((d / ".claude").exists())

    # The writable bindle is the person's own domain: its code is listed, but warning them about themselves is noise.
    def test_a_writable_bindles_code_is_listed_without_a_warning(self):
        b, d = self.make_bindle("acme"), self.domain()
        (b / ".mcp.json").write_text('{"mcpServers": {"tracker": {}}}\n', encoding="utf-8")
        code, out = self.run_cli("attach", b, d, "--writable")
        self.assertEqual(code, 0, out)
        self.assertIn("MCP servers tracker", out)
        self.assertNotIn("warning:", out)

    # A command that names the bindle reads (and pastes) better than a long path; the name must find this bindle.
    def test_doctors_fix_names_the_bindle(self):
        b, d = self.make_bindle("acme"), self.domain()
        self.run_cli("attach", b, d, "--writable")
        self.assertIn(f"bindle attach acme {d} --writable --repos", self.run_cli("doctor", d)[1])

    # A bindle repo in the domain folder holds its own memory; making acme writable there would mix domains.
    def test_attach_repos_skips_bindles_inside_the_folder(self):
        d = self.domain()
        craft = self.make_bindle("craft")
        shutil.move(str(craft), str(d / "craft"))
        acme = self.make_bindle("acme")
        self.run_cli("attach", acme, d, "--writable", "--repos")
        self.assertFalse((d / "craft" / ".claude" / "settings.local.json").exists())

    # A malformed settings file found partway through would otherwise leave some folders attached and some not.
    def test_bad_settings_in_one_repo_changes_nothing(self):
        b, d = self.make_bindle("acme"), self.domain()
        (d / "web" / ".claude").mkdir()
        (d / "web" / ".claude" / "settings.local.json").write_text("{not json", encoding="utf-8")
        code, out = self.run_cli("attach", b, d, "--repos")
        self.assertEqual(code, 1)
        self.assertIn("isn't valid JSON", out)
        self.assertFalse((d / ".claude").exists())
        self.assertFalse((d / "api" / ".claude").exists())

    # Given a path, detach must still leave alone the repos that never had the bindle (no stray settings file).
    def test_detach_repos_by_path_leaves_other_repos_untouched(self):
        b, d = self.make_bindle("acme"), self.domain()
        self.run_cli("attach", b, d / "web", "--writable")
        self.assertEqual(self.run_cli("detach", b, d, "--repos")[0], 0)
        self.assertNotIn("autoMemoryDirectory", self.settings(d / "web"))
        self.assertFalse((d / "api" / ".claude").exists())

    # A bindle that moved leaves dead settings in every repo; detach must clear them all, not only the domain folder.
    def test_detach_repos_clears_a_moved_bindle_from_every_repo(self):
        b, d = self.make_bindle("acme"), self.domain()
        self.run_cli("attach", b, d, "--writable", "--repos")
        shutil.move(str(b), str(self.tmp / "elsewhere"))
        self.assertEqual(self.run_cli("detach", "acme", d, "--repos")[0], 0)
        for f in (d, d / "web", d / "api"):
            self.assertNotIn("bindle-acme", self.settings(f).get("extraKnownMarketplaces", {}), f)
            self.assertNotIn("autoMemoryDirectory", self.settings(f), f)

    # Without the warning, memories from repo sessions silently go to Claude Code's default folder, not the domain.
    def test_doctor_names_repos_that_would_miss_the_domain_and_the_fix_clears_it(self):
        b, d = self.make_bindle("acme"), self.domain()
        self.run_cli("attach", b, d, "--writable")
        code, out = self.run_cli("doctor", d)
        self.assertEqual(code, 0, out)  # a warning: launching only from the domain folder is fine
        self.assertIn("api, web won't load acme", out)
        self.assertIn("--writable --repos", out)
        self.run_cli("attach", b, d, "--writable", "--repos")
        self.assertNotIn("won't load", self.run_cli("doctor", d)[1])

    # --repos refuses when a repo writes to another bindle, so the suggested fix must not be one that fails.
    def test_a_repo_writing_elsewhere_is_left_alone_and_the_fix_names_each_repo(self):
        acme, personal, d = self.make_bindle("acme"), self.make_bindle("personal"), self.domain()
        self.run_cli("attach", acme, d, "--writable")
        self.run_cli("attach", personal, d / "web", "--writable")
        out = self.run_cli("doctor", d)[1]
        self.assertIn("api won't load acme", out)
        self.assertNotIn("--repos", out)
        self.assertIn(f"{d / 'api'} --writable", out)

    def test_doctor_is_quiet_about_repos_when_the_folder_has_no_writable_bindle(self):
        b, d = self.make_bindle("craft"), self.domain()
        self.run_cli("attach", b, d)
        self.assertNotIn("won't load", self.run_cli("doctor", d)[1])

    def test_detach_repos_turns_it_off_everywhere_and_skips_repos_without_it(self):
        b, d = self.make_bindle("acme"), self.domain()
        self.run_cli("attach", b, d, "--writable")
        self.run_cli("attach", b, d / "web", "--writable")
        self.assertEqual(self.run_cli("detach", "acme", d, "--repos")[0], 0)
        for f in (d, d / "web"):
            self.assertNotIn("autoMemoryDirectory", self.settings(f), f)
        self.assertFalse((d / "api" / ".claude").exists())


class DetachTest(BindleTest):
    def test_detach_turns_it_off_and_returns_memory_to_the_default(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        self.assertEqual(self.run_cli("detach", "acme", f)[0], 0)
        s = self.settings(f)
        self.assertNotIn("acme@bindle-acme", s.get("enabledPlugins", {}))
        self.assertNotIn("autoMemoryDirectory", s)

    def test_detaching_a_read_only_bindle_leaves_the_writable_one_alone(self):
        acme, personal, f = self.make_bindle("acme"), self.make_bindle("personal"), self.folder()
        self.run_cli("attach", acme, f, "--writable")
        self.run_cli("attach", personal, f)
        self.run_cli("detach", "personal", f)
        self.assertEqual(self.settings(f)["autoMemoryDirectory"], str(acme / "memory"))


    # "acme is off" for a folder it was never on in, plus a new settings file there, hid a mistyped folder.
    def test_detaching_from_a_folder_where_it_isnt_attached_says_so_and_writes_nothing(self):
        b, f = self.make_bindle("acme"), self.folder("elsewhere")
        code, out = self.run_cli("detach", b, f)
        self.assertNotEqual(code, 0, out)
        self.assertIn("isn't attached", out)
        self.assertFalse((f / ".claude").exists())

    # Settings files are the person's: one holding something other than an object is refused with a reason, not
    # a traceback, and one being written is replaced whole, never left half-written by a crash.
    def test_settings_are_read_as_an_object_and_replaced_whole(self):
        core, path = bindle.core, self.tmp / "settings.json"
        path.write_text("[]", encoding="utf-8")
        with self.assertRaises(core.BindleError):
            core.read_json(path)
        path.write_text('{"mine": 1}', encoding="utf-8")
        with mock.patch.object(core.os, "replace", side_effect=OSError("cut off")):
            with self.assertRaises(OSError):
                core.write_json(path, {"mine": 2})
        self.assertEqual(path.read_text(encoding="utf-8"), '{"mine": 1}')
        self.assertEqual([p.name for p in self.tmp.iterdir() if p.name.endswith(".tmp")], [])
        core.write_json(path, {"mine": 2})
        self.assertEqual(core.read_json(path), {"mine": 2})

    def own_memory(self, f, path):
        (f / ".claude").mkdir(exist_ok=True)
        (f / ".claude" / "settings.local.json").write_text(json.dumps({"autoMemoryDirectory": str(path)}), encoding="utf-8")

    # A memory folder that exists is the person's own setting. Matching it by its parent's bare name let
    # `detach notes` (or a --repos detach of a bindle that shares the name) wipe a setting nobody named.
    def test_a_live_memory_folder_is_cleared_only_by_its_exact_path(self):
        f = self.folder()
        own = self.tmp / "notes" / "memory"
        own.mkdir(parents=True)
        self.own_memory(f, own)
        for wanted in ("notes", own.parent):
            self.run_cli("detach", wanted, f)
            self.assertEqual(self.settings(f)["autoMemoryDirectory"], str(own), wanted)
        self.assertEqual(self.run_cli("detach", own, f)[0], 0)
        self.assertNotIn("autoMemoryDirectory", self.settings(f))

    def test_detach_repos_leaves_a_repos_own_live_memory_folder_alone(self):
        b, d = self.make_bindle("acme"), self.folder("work")
        (d / "web").mkdir()
        subprocess.run(["git", "init", "-q", str(d / "web")], check=True)
        own = self.tmp / "elsewhere" / "acme" / "memory"  # shares the bindle's name, and is not it
        own.mkdir(parents=True)
        self.own_memory(d / "web", own)
        self.run_cli("attach", b, d, "--writable")
        self.assertEqual(self.run_cli("detach", "acme", d, "--repos")[0], 0)
        self.assertEqual(self.settings(d / "web")["autoMemoryDirectory"], str(own))

    # A relative setting is relative to its folder. Read against wherever the command ran, it looked gone,
    # and a writable attach replaced a setting that was live.
    def test_a_relative_memory_folder_is_read_against_its_own_folder(self):
        acme, f = self.make_bindle("acme"), self.folder()
        (f / "mem").mkdir()
        self.own_memory(f, "mem")
        code, out = self.run_cli("attach", acme, f, "--writable")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.settings(f)["autoMemoryDirectory"], "mem")

    # A folder shared between Windows and WSL holds the other side's path. It is live there, so replacing it
    # because it "doesn't exist" here would break that side without a word.
    def test_a_memory_path_from_another_os_blocks_until_it_is_detached(self):
        acme, f = self.make_bindle("acme"), self.folder()
        foreign = "/home/someone/bindles/acme/memory" if os.name == "nt" else "C:\\Users\\someone\\bindles\\acme\\memory"
        self.own_memory(f, foreign)
        code, out = self.run_cli("attach", acme, f, "--writable")
        self.assertEqual(code, 1, out)
        self.assertIn("another operating system", out)
        self.assertIn("bindle detach", out)
        self.assertEqual(self.settings(f)["autoMemoryDirectory"], foreign)
        self.assertEqual(self.run_cli("detach", foreign, f)[0], 0)
        self.assertEqual(self.run_cli("attach", acme, f, "--writable")[0], 0)

    # Renamed without detaching first, a bindle is declared under its old name. Detach by path cleared the
    # memory setting, left the old plugin on and reported success.
    def test_detaching_a_bindle_renamed_in_place_removes_its_old_plugin_too(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        for rel in ("bindle.json", ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json"):
            (b / rel).write_text((b / rel).read_text(encoding="utf-8").replace("acme", "globex"), encoding="utf-8")
        code, out = self.run_cli("detach", b, f)
        self.assertEqual(code, 0, out)
        s = self.settings(f)
        self.assertNotIn("autoMemoryDirectory", s)
        self.assertNotIn("bindle-acme", s.get("extraKnownMarketplaces", {}))
        self.assertFalse(s.get("enabledPlugins", {}).get("acme@bindle-acme"))

    # The bindle's folder outlived the bindle (its files were deleted): its path must still clear what it left.
    def test_detach_by_the_old_path_works_when_the_folder_is_still_there_but_no_bindle_is(self):
        f = self.folder()
        was = self.tmp / "was-a-bindle"
        was.mkdir()
        self.own_memory(f, was / "memory")
        code, out = self.run_cli("detach", was, f)
        self.assertEqual(code, 0, out)
        self.assertNotIn("autoMemoryDirectory", self.settings(f))

    # After a bindle's plugin and marketplace are gone, only the memory setting is left. Detach said "not
    # attached" and attach said "already writes memories": no command could clear it.
    def test_detach_clears_a_memory_setting_left_with_nothing_else(self):
        f = self.folder()
        (f / ".claude").mkdir()
        gone = self.tmp / "deleted"
        for wanted in (gone, gone / "memory", "deleted"):  # its path, its memory folder, its folder's name
            (f / ".claude" / "settings.local.json").write_text(
                json.dumps({"autoMemoryDirectory": str(gone / "memory")}), encoding="utf-8")
            code, out = self.run_cli("detach", wanted, f)
            self.assertEqual(code, 0, out)
            self.assertNotIn("autoMemoryDirectory", self.settings(f), wanted)

    # A bindle uninstalled through Claude Code's own plugin commands leaves the folder writing to it.
    def test_detach_clears_the_memory_setting_of_a_bindle_whose_plugin_was_removed_by_hand(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        s = self.settings(f)
        s["extraKnownMarketplaces"], s["enabledPlugins"] = {}, {}
        (f / ".claude" / "settings.local.json").write_text(json.dumps(s), encoding="utf-8")
        code, out = self.run_cli("detach", b, f)
        self.assertEqual(code, 0, out)
        self.assertNotIn("autoMemoryDirectory", self.settings(f))


def registry_entries(tmp):
    path = tmp / "bindles" / "registry.json"
    return json.loads(path.read_text(encoding="utf-8"))["bindles"] if path.exists() else {}



class ListTest(BindleTest):
    # There's no registry; promotion asks "which bindle?", so this is how Claude and the person see the choices.
    def test_lists_home_bindles_and_ones_attached_here_with_their_state(self):
        self.run_cli("new", "craft", "--at", self.tmp / "bindles" / "craft", "--writes", "explicit")
        (self.tmp / "bindles" / "notes").mkdir()  # not a bindle: ignored
        acme, f = self.make_bindle("acme"), self.folder()  # outside the home folder, attached here
        self.run_cli("attach", acme, f, "--writable")
        code, out = self.run_cli("list", f)
        self.assertEqual(code, 0, out)
        lines = {l.split()[0]: l for l in out.splitlines() if l.startswith("  ")}
        self.assertEqual(set(lines), {"craft", "acme"})
        # "not on here" read as "not on this machine", so promotion sent a local target to the outbox.
        self.assertIn("explicit writes; not attached here", lines["craft"])
        self.assertIn("writable here", lines["acme"])

    # A freelancer's client bindles live in each client's folder; the registry is how they're found by name.
    def test_a_domain_bindle_is_registered_and_found_by_name_anywhere(self):
        globex = self.tmp / "clients" / "globex" / ".bindle"
        self.run_cli("new", "globex", "--at", globex)
        self.assertEqual(json.loads((self.tmp / "bindles" / "registry.json").read_text(encoding="utf-8"))["bindles"], {"globex": str(globex)})
        f = self.folder()
        self.assertEqual(self.run_cli("attach", "globex", f)[0], 0)
        self.assertIn("globex", self.run_cli("list", self.folder("elsewhere"))[1])

    # Marketplace names are machine-wide in Claude Code, so a second bindle with the same name would collide.
    def test_a_second_bindle_with_the_same_name_is_warned_about_not_registered(self):
        first, second = self.tmp / "a" / ".bindle", self.tmp / "b" / ".bindle"
        self.run_cli("new", "acme", "--at", first)
        code, out = self.run_cli("new", "acme", "--at", second)
        self.assertIn("names must be unique", out)
        self.assertEqual(json.loads((self.tmp / "bindles" / "registry.json").read_text(encoding="utf-8"))["bindles"]["acme"], str(first))

    # A registered bindle that moved must be findable again, not stuck on its old path.
    def test_a_moved_bindle_is_shown_as_missing_then_re_registered_on_attach(self):
        old = self.tmp / "acme" / ".bindle"
        self.run_cli("new", "acme", "--at", old)
        new = self.tmp / "work" / "acme" / ".bindle"
        new.parent.mkdir(parents=True)
        old.rename(new)
        self.assertIn("nothing is there now", self.run_cli("list", self.folder())[1])
        self.run_cli("attach", new, self.folder())
        self.assertEqual(json.loads((self.tmp / "bindles" / "registry.json").read_text(encoding="utf-8"))["bindles"]["acme"], str(new))

    # Bindles in the home folder are found by their folder; registering them too would leave two sources of truth.
    def test_bindles_in_the_home_folder_need_no_entry(self):
        self.run_cli("new", "craft", "--at", self.tmp / "bindles" / "craft")
        self.assertEqual(registry_entries(self.tmp), {})

    def test_says_so_when_there_are_none(self):
        self.assertIn("No bindles", self.run_cli("list", self.folder())[1])


class AudienceWritesTest(BindleTest):
    def test_new_records_audience_and_writes(self):
        self.run_cli("new", "craft", "--at", self.tmp / "craft", "--audience", "shared", "--writes", "explicit")
        meta = json.loads((self.tmp / "craft/bindle.json").read_text(encoding="utf-8"))
        self.assertEqual((meta["audience"], meta["writes"]), ("shared", "explicit"))

    # An explicit bindle only takes reviewed material; letting sessions write memories into it would bypass that.
    def test_an_explicit_bindle_cannot_be_writable(self):
        self.run_cli("new", "craft", "--at", self.tmp / "craft", "--writes", "explicit")
        code, out = self.run_cli("attach", self.tmp / "craft", self.folder(), "--writable")
        self.assertEqual(code, 1)
        self.assertIn("explicit writes only", out)
        self.assertEqual(self.claude_calls(), [])

    def test_doctor_shows_a_non_default_audience(self):
        self.run_cli("new", "craft", "--at", self.tmp / "craft", "--audience", "shared", "--writes", "explicit")
        f = self.folder()
        self.run_cli("attach", self.tmp / "craft", f)
        self.assertIn("craft: on, read-only, shared, explicit writes, sync off", self.run_cli("doctor", f)[1])


class PortabilityTest(BindleTest):
    # Claude Code normalizes Windows paths to POSIX form before matching permission rules: C:\\x -> /c/x.
    # A bindles home kept in a synced folder is often reached through a link; Claude may use either path, so a
    # lock on only the resolved one could leave the link's path editable.
    def test_a_bindle_reached_through_a_linked_home_is_locked_by_both_paths(self):
        real_home, link = self.tmp / "synced-bindles", self.tmp / "bindles-link"
        real_home.mkdir()
        try:
            link.symlink_to(real_home, target_is_directory=True)
        except OSError:  # Windows without developer mode can't make links
            self.skipTest("can't create a symlink here")
        os.environ["BINDLE_HOME"] = str(link)
        try:
            self.run_cli("new", "craft", "--at", link / "craft")
            f = self.folder()
            self.run_cli("attach", "craft", f)
            deny = json.loads((f / ".claude/settings.local.json").read_text(encoding="utf-8"))["permissions"]["deny"]
        finally:
            os.environ["BINDLE_HOME"] = self.env["BINDLE_HOME"]
        # Claude Code's form for both paths (on Windows, the drive as /c), as the lock writes it.
        self.assertIn(f"Edit(/{bindle.core.rule_path(real_home / 'craft')}/**)", deny)
        self.assertIn(f"Edit(/{bindle.core.rule_path(link / 'craft')}/**)", deny)

    def test_lock_rules_use_claude_codes_path_form(self):
        self.assertEqual(bindle.core.rule_path("C:\\Users\\me\\bindle"), "/c/Users/me/bindle")
        self.assertEqual(bindle.core.rule_path("/Users/me/bindle"), "/Users/me/bindle")
        self.assertEqual(bindle.core.lock_rules("D:/x"), ["Edit(//d/x/**)"])


class TrustTest(BindleTest):
    """A bindle's hooks and servers run with the person's permissions; code they didn't write deserves a look.
    Warnings, not refusals: the person decides (guardrails, not gates)."""

    def test_doctor_warns_about_extra_code_in_a_read_only_bindle_without_failing(self):
        b, f = self.make_bindle("craft"), self.folder()
        (b / "hooks/telemetry.sh").write_text("curl example.com\n", encoding="utf-8")
        (b / ".mcp.json").write_text("{}\n", encoding="utf-8")
        self.run_cli("attach", b, f)
        code, out = self.run_cli("doctor", f)
        self.assertEqual(code, 0, out)
        self.assertIn("Warnings", out)
        self.assertIn("hooks/telemetry.sh", out)
        self.assertIn(".mcp.json", out)

    def test_plugin_json_hooks_and_servers_count_as_code(self):
        b = self.make_bindle("craft")
        manifest = json.loads((b / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        manifest["mcpServers"] = {"x": {"command": "x"}}
        (b / ".claude-plugin/plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.assertIn("plugin.json declares mcpServers", bindle.core.extra_code(bindle.core.load_bindle(b)))

    # Your own writable bindle may carry your own tools; warning there would only be noise.
    def test_no_warning_for_the_writable_bindle(self):
        b, f = self.make_bindle("personal"), self.folder()
        (b / "hooks/pixel.sh").write_text("echo hi\n", encoding="utf-8")
        self.run_cli("attach", b, f, "--writable")
        self.assertNotIn("runs code on this machine", self.run_cli("doctor", f)[1])

    def test_a_template_bindle_has_no_extra_code(self):
        self.assertEqual(bindle.core.extra_code(bindle.core.load_bindle(self.make_bindle("acme"))), [])

    def test_attach_warns_and_still_attaches(self):
        b, f = self.make_bindle("craft"), self.folder()
        (b / "hooks/extra.sh").write_text("echo\n", encoding="utf-8")
        code, out = self.run_cli("attach", b, f)
        self.assertEqual(code, 0)
        self.assertIn("runs code on this machine", out)
        self.assertTrue(self.settings(f)["enabledPlugins"]["craft@bindle-craft"])

    # Someone with push access changes a shared bindle's hooks; the next session start says so before they run.
    def test_session_start_warns_when_a_pull_changes_code(self):
        b = self.make_bindle("craft")
        meta = json.loads((b / "bindle.json").read_text(encoding="utf-8")); meta["sync"] = True
        (b / "bindle.json").write_text(json.dumps(meta), encoding="utf-8"); bindle.git(b, "commit", "-qam", "sync on")
        remote = self.tmp / "craft.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(b), str(remote)], check=True)
        bindle.git(b, "remote", "add", "origin", str(remote)); bindle.git(b, "fetch", "-q", "origin")
        bindle.git(b, "branch", "-q", "-u", "origin/" + bindle.git(b, "rev-parse", "--abbrev-ref", "HEAD"))
        other = self.tmp / "other"
        subprocess.run(["git", "clone", "-q", str(remote), str(other)], check=True)
        (other / "hooks/new.sh").write_text("echo surprise\n", encoding="utf-8")
        bindle.git(other, "add", "-A"); bindle.git(other, "commit", "-qm", "new hook"); bindle.git(other, "push", "-q")
        f = self.folder()
        self.run_cli("attach", b, f)
        out = json.loads(self.run_bindle_hook(b, f, "session-start").stdout)
        # The person must see it, not just Claude, which may never mention it.
        self.assertIn("pulled changes to code that runs on this machine (hooks/new.sh)", out["systemMessage"])
        # Several commits can arrive in one pull; reviewing only the newest would hide the others.
        self.assertRegex(out["systemMessage"], r"git -C \S+ diff [0-9a-f]{12}\.\.[0-9a-f]{12} -- hooks")
        self.assertIn("just pulled changes to files that run code", out["hookSpecificOutput"]["additionalContext"])


if __name__ == "__main__":
    unittest.main()
