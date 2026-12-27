"""Install, update, the session check and the MCP server. Shared fixture: tests/support.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import (  # noqa: E402
    bindle, BindleTest, git_bash, json, mock, os, subprocess, time, unittest,
)


class InstallCase(BindleTest):
    """The fixture for install and update tests. It has no tests of its own, so its subclasses run only theirs."""

    def setUp(self):
        super().setUp()
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.saved_home = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE", "CLAUDE_CONFIG_DIR")}
        for k in ("HOME", "USERPROFILE"):  # Path.home() reads USERPROFILE on Windows, HOME elsewhere
            os.environ[k] = str(self.home)
        # A person without CLAUDE_CONFIG_DIR: the user settings and CLAUDE.md are in the fake home's .claude.
        os.environ.pop("CLAUDE_CONFIG_DIR", None)

    def tearDown(self):
        for k, v in self.saved_home.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        super().tearDown()

    def link(self, dest, target):
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            dest.symlink_to(target)
        except OSError:
            self.skipTest("symlinks aren't available")


class InstallTest(InstallCase):
    def test_installs_the_cli_on_path(self):
        self.assertEqual(self.run_cli("install")[0], 0)
        if bindle.core.WINDOWS:
            self.assertIn(str(bindle.BASE / "bin" / "bindle"), (self.home / ".local/bin/bindle.cmd").read_text(encoding="utf-8"))
        else:
            self.assertEqual(os.readlink(self.home / ".local/bin/bindle"), str(bindle.BASE / "bin/bindle"))
        self.assertFalse((self.home / ".claude/commands/bindle.md").exists(),
                         "install no longer links commands; the plugin provides them")

    def test_installing_twice_is_fine(self):
        self.run_cli("install")
        self.assertEqual(self.run_cli("install")[0], 0)

    # A real file there is the person's own; replacing it would lose their work.
    def test_refuses_to_replace_a_real_file(self):
        (self.home / ".local/bin").mkdir(parents=True)
        (self.home / ".local/bin/bindle").write_text("mine", encoding="utf-8")
        self.assertEqual(self.run_cli("install")[0], 1)
        self.assertEqual((self.home / ".local/bin/bindle").read_text(encoding="utf-8"), "mine")

    # The plugin move emptied global/, so the old links dangle; if cleanup misses them, /bindle stays a dead link.
    def test_cleanup_removes_old_links_whose_target_is_gone(self):
        cmd, skill = self.home / ".claude/commands/bindle.md", self.home / ".claude/skills/bindle-promote"
        self.link(cmd, self.tmp / "old/global/commands/bindle.md")
        self.link(skill, self.tmp / "old/global/skills/bindle-promote")
        self.assertEqual(self.run_cli("install", "--cleanup")[0], 0)
        self.assertFalse(cmd.is_symlink() or skill.is_symlink())

    # A link the person made there themselves is theirs; cleanup must not delete it.
    def test_cleanup_keeps_a_link_bindle_didnt_make(self):
        cmd = self.home / ".claude/commands/bindle.md"
        self.link(cmd, self.tmp / "mine/bindle.md")
        self.run_cli("install", "--cleanup")
        self.assertTrue(cmd.is_symlink())

    # Adding bindle's marketplace looks like an install but isn't; without a warning, /bindle is just missing.
    def test_doctor_warns_when_bindles_plugin_isnt_installed(self):
        f = self.folder()
        self.assertIn("claude plugin install bindle@bindle", self.run_cli("doctor", f)[1])
        (self.home / ".claude").mkdir(exist_ok=True)
        (self.home / ".claude/settings.json").write_text(json.dumps({"enabledPlugins": {"bindle@bindle": True}}), encoding="utf-8")
        self.assertNotIn("bindle@bindle", self.run_cli("doctor", f)[1])

    def test_doctor_points_old_links_to_cleanup(self):
        self.link(self.home / ".claude/commands/bindle.md", self.tmp / "old/global/commands/bindle.md")
        self.assertIn("bindle install --cleanup", self.run_cli("doctor", self.folder())[1])


class McpLaunchTest(unittest.TestCase):
    # Claude Code starts MCP servers from the system PATH (cmd.exe on Windows), not Git Bash, and Git for
    # Windows doesn't put bash on PATH: a command of "bash" there means the bindle tools never load and
    # /bindle:onboard can't call them. bin/py must run on its own (shebang, exec bit) and have a Windows twin.
    def test_mcp_server_starts_without_bash_on_path(self):
        cfg = json.loads((bindle.BASE / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["bindle"]
        self.assertEqual(cfg["command"], "${CLAUDE_PLUGIN_ROOT}/bin/py")
        self.assertTrue((bindle.BASE / "bin" / "py.cmd").is_file(), "no bin/py.cmd for Windows to find through PATHEXT")
        self.assertTrue((bindle.BASE / "bin" / "py").read_text(encoding="utf-8").startswith("#!"))
        mode = subprocess.run(["git", "-C", str(bindle.BASE), "ls-files", "-s", "bin/py"],
                              capture_output=True, text=True).stdout.split()
        if mode:  # in a git checkout: the exec bit is what lets macOS and Linux run bin/py directly
            self.assertEqual(mode[0], "100755")

    @unittest.skipUnless(os.name == "nt", "cmd.exe only")
    def test_mcp_server_answers_initialize_through_cmd(self):
        init = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}})
        root = str(bindle.BASE)
        out = subprocess.run(f'cmd /d /s /c "{root}/bin/py {root}/bin/bindle-server"', input=init + "\n",
                             capture_output=True, text=True, timeout=30).stdout
        self.assertIn('"serverInfo"', out)


class McpFolderTest(BindleTest):
    # The server runs from the folder the session started in. Asked about another folder, it must act on the
    # one passed: otherwise "detach acme from ~/globex" fails or turns it off in the wrong place, and doctor
    # describes the session's folder while the person reads it as the one they named (issue #24).
    def call(self, cwd, name, arguments):
        msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                    "protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": name, "arguments": arguments}}]
        out = subprocess.run([sys.executable, str(bindle.BASE / "bin" / "bindle-server")], cwd=str(cwd),
                             input="".join(json.dumps(m) + "\n" for m in msgs), capture_output=True,
                             text=True, encoding="utf-8", timeout=60).stdout
        result = next(m for m in map(json.loads, out.splitlines()) if m.get("id") == 2)["result"]
        return result.get("isError", False), result["content"][0]["text"]

    def test_tools_act_on_the_folder_passed_not_the_one_the_server_runs_in(self):
        b, target, elsewhere = self.make_bindle("acme"), self.folder("target"), self.folder("elsewhere")
        self.run_cli("attach", b, target, "--writable")

        failed, out = self.call(elsewhere, "doctor", {"folder": str(target)})
        self.assertFalse(failed, out)
        self.assertIn("acme: on, writable", out)

        failed, out = self.call(elsewhere, "detach", {"bindle": "acme", "folder": str(target)})
        self.assertFalse(failed, out)
        self.assertNotIn("acme@bindle-acme", self.settings(target).get("enabledPlugins", {}))
        self.assertFalse((elsewhere / ".claude").exists(), "the server's own folder was touched")


    # Claude Code sends UTF-8. Windows read it in the machine's code page, so a folder named café was created as
    # cafÃ©, and a curly quote in an argument crashed the call.
    def test_arguments_outside_ascii_arrive_as_sent(self):
        at = self.tmp / "caf\u00e9-bindle"
        msg = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "new", "arguments": {"name": "cafe", "at": str(at)}}}
        sent = (json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8")  # the character itself, not a \u escape
        out = subprocess.run([sys.executable, str(bindle.BASE / "bin" / "bindle-server")], cwd=str(self.tmp), input=sent,
                             capture_output=True, timeout=60).stdout.decode("utf-8")
        self.assertTrue((at / "bindle.json").exists(), out)


class ReleaseCheckTest(BindleTest):
    """Nobody runs `git pull` in bindle unprompted, so a fix that shipped never arrives. The check must also never
    make a session wait on the network, or fetch at every start."""

    def test_a_new_tag_is_fetched_in_the_background_once_a_day_and_named(self):
        from bindle import commands
        origin, clone = self.tmp / "origin", self.tmp / "clone"
        subprocess.run(["git", "init", "-q", str(origin)], check=True)
        subprocess.run(["git", "-C", str(origin), "commit", "-q", "--allow-empty", "-m", "first"], check=True)
        subprocess.run(["git", "-C", str(origin), "tag", "v0.0.1"], check=True)
        subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True)
        self.assertIsNone(commands.newer_release(clone))  # an older tag isn't an update
        subprocess.run(["git", "-C", str(origin), "tag", "v99.0.0"], check=True)
        self.assertIsNone(commands.newer_release(clone))  # not fetched yet: nothing local says so
        fetch = commands.refresh_tags(clone)
        self.assertIsNotNone(fetch)
        self.assertEqual(fetch.wait(timeout=30), 0)
        self.assertEqual(commands.newer_release(clone), "99.0.0")
        self.assertIsNone(commands.refresh_tags(clone))  # fetched today: no second fetch

    # Most people have bindle only as a plugin: a copy without git, which could never see a new tag, so the
    # plugin sat on an old version with nothing saying so. It asks the remote and leaves Claude Code's clone alone.
    def test_a_plugin_install_hears_of_a_release_without_touching_claude_codes_clone(self):
        from bindle import commands
        origin, clone = self.tmp / "origin", self.tmp / "claude-config" / "plugins" / "marketplaces" / "bindle"
        subprocess.run(["git", "init", "-q", str(origin)], check=True)
        subprocess.run(["git", "-C", str(origin), "commit", "-q", "--allow-empty", "-m", "first"], check=True)
        subprocess.run(["git", "-C", str(origin), "tag", "v0.0.1"], check=True)
        self.assertIsNone(commands.refresh_release_list())  # no marketplace clone: nothing to ask
        clone.parent.mkdir(parents=True)
        subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True)
        subprocess.run(["git", "-C", str(origin), "tag", "v99.0.0"], check=True)
        self.assertIsNone(commands.listed_release())
        asked = commands.refresh_release_list()
        self.assertEqual(asked.wait(timeout=30), 0)
        listed = commands.release_list()
        age = lambda path, seconds: os.utime(path, (time.time() - seconds, time.time() - seconds))
        age(listed.with_suffix(".new"), 10)  # an answer is taken once it has had time to be complete
        self.assertEqual(commands.listed_release(), "99.0.0")
        self.assertIsNone(commands.refresh_release_list())  # asked today: not again
        self.assertNotIn("v99.0.0", bindle.git(clone, "tag", "--list"))
        # Offline the next day: the failed run must not empty the list, or the release it named goes unmentioned
        # and nothing asks again until tomorrow.
        age(listed, 2 * 86400)
        bindle.git(clone, "remote", "set-url", "origin", str(self.tmp / "unreachable"))
        self.assertNotEqual(commands.refresh_release_list().wait(timeout=30), 0)
        age(listed.with_suffix(".new"), 10)
        self.assertEqual(commands.listed_release(), "99.0.0")
        self.assertIsNotNone(commands.refresh_release_list())  # and it asks again next time


class UpdateTest(InstallCase):
    """`bindle update` is the one step people remember; it must pull bindle safely and leave every bindle current."""

    def clone_pair(self):
        origin, clone = self.tmp / "origin", self.tmp / "clone"
        subprocess.run(["git", "init", "-q", str(origin)], check=True)
        (origin / "f.txt").write_text("1\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(origin), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(origin), "commit", "-qm", "one"], check=True)
        subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True)
        return origin, clone

    # Pulling bindle must never merge over someone's own edits to it.
    def test_pull_fast_forwards_a_clean_clone_and_refuses_a_dirty_one(self):
        from bindle import upgrade
        origin, clone = self.clone_pair()
        (origin / "f.txt").write_text("2\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(origin), "commit", "-qam", "two"], check=True)
        self.assertTrue(upgrade.pull_bindle(clone))
        self.assertEqual((clone / "f.txt").read_text(encoding="utf-8"), "2\n")
        self.assertFalse(upgrade.pull_bindle(clone))  # nothing new
        (clone / "f.txt").write_text("mine\n", encoding="utf-8")
        with self.assertRaises(bindle.core.BindleError):
            upgrade.pull_bindle(clone)
        self.assertEqual((clone / "f.txt").read_text(encoding="utf-8"), "mine\n")

    # main can hold merged changes that aren't released yet; an update must install a release, the same thing a
    # plugin install gets, and must not drag someone who moved past it on purpose back.
    def test_pull_moves_to_the_newest_release_not_to_unreleased_changes(self):
        from bindle import upgrade
        origin, clone = self.clone_pair()
        g = lambda *a: subprocess.run(["git", "-C", str(origin), *a], check=True, capture_output=True)
        commit = lambda text: ((origin / "f.txt").write_text(text, encoding="utf-8"), g("commit", "-qam", text.strip()))
        commit("released\n")
        g("tag", "v1.0.0")
        g("tag", "v0.9.0", "HEAD~1")  # the newest by number wins, not the last one made
        commit("unreleased\n")
        self.assertTrue(upgrade.pull_bindle(clone))
        self.assertEqual((clone / "f.txt").read_text(encoding="utf-8"), "released\n")
        self.assertFalse(upgrade.pull_bindle(clone))  # the unreleased change alone is nothing to update to
        subprocess.run(["git", "-C", str(clone), "merge", "-q", "--ff-only", "@{upstream}"], check=True)
        self.assertFalse(upgrade.pull_bindle(clone))
        self.assertEqual((clone / "f.txt").read_text(encoding="utf-8"), "unreleased\n")
        commit("next release\n")
        g("tag", "v1.1.0")
        commit("unreleased again\n")
        self.assertTrue(upgrade.pull_bindle(clone))
        self.assertEqual((clone / "f.txt").read_text(encoding="utf-8"), "next release\n")

    # The notice and update must agree on what a release is: a tag that isn't on the branch update follows would be
    # announced at every session start and never installed.
    def test_the_release_notice_counts_only_tags_update_would_move_to(self):
        from bindle import commands
        origin, clone = self.clone_pair()
        g = lambda *a: subprocess.run(["git", "-C", str(origin), *a], check=True, capture_output=True)
        g("checkout", "-q", "-b", "side"); g("commit", "-q", "--allow-empty", "-m", "side"); g("tag", "v99.0.0")
        subprocess.run(["git", "-C", str(clone), "fetch", "-q", "--tags"], check=True)
        self.assertIsNone(commands.newer_release(clone))
        g("checkout", "-q", "-"); g("commit", "-q", "--allow-empty", "-m", "next"); g("tag", "v98.0.0")
        subprocess.run(["git", "-C", str(clone), "fetch", "-q", "--tags"], check=True)
        self.assertEqual(commands.newer_release(clone), "98.0.0")

    # Now that update moves to a tag, someone will check a tag out by hand; "couldn't fetch (see above)" with
    # nothing above told them nothing.
    def test_pull_says_why_when_the_clone_follows_no_remote_branch(self):
        from bindle import upgrade
        origin, clone = self.clone_pair()
        subprocess.run(["git", "-C", str(clone), "checkout", "-q", "--detach"], check=True)
        with self.assertRaises(bindle.core.BindleError) as e:
            upgrade.pull_bindle(clone)
        self.assertIn("isn't on a branch that follows a remote", str(e.exception))

    def outdated_bindle_with_a_remote(self, name, sync):
        b = self.tmp / f"bindle-{name}"
        self.assertEqual(self.run_cli("new", name, "--at", b, *(["--sync"] if sync else []))[0], 0)
        remote = self.tmp / f"{name}.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(b), str(remote)], check=True)
        bindle.git(b, "remote", "add", "origin", str(remote))
        bindle.git(b, "push", "-q", "-u", "origin", "HEAD")
        with open(b / "hooks/run", "a", encoding="utf-8") as f:
            f.write("# older\n")
        bindle.git(b, "commit", "-qam", "older hook"); bindle.git(b, "push", "-q")
        return b, remote

    # An upgrade left on one machine gets made again on the next, and the two commits collide. But a bindle
    # with sync off is one its person pushes by hand: update must not start pushing it unasked.
    def test_update_pushes_the_upgrade_for_bindles_that_sync_and_leaves_the_rest(self):
        synced, synced_remote = self.outdated_bindle_with_a_remote("acme", sync=True)
        manual, manual_remote = self.outdated_bindle_with_a_remote("globex", sync=False)
        manual_head = bindle.git(manual_remote, "rev-parse", "HEAD")
        code, out = self.run_cli("update", "--after-pull")
        self.assertEqual(code, 0, out)
        self.assertEqual(bindle.git(synced_remote, "rev-parse", "HEAD"), bindle.git(synced, "rev-parse", "HEAD"))
        self.assertEqual(bindle.git(manual_remote, "rev-parse", "HEAD"), manual_head)
        self.assertIn(f"git -C {manual} push", out)

    # The tool Claude calls must mean the same as the bare command: leave the choice to bindle.
    def test_the_update_tool_leaves_pushing_to_the_default(self):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("bindle_server", str(bindle.BASE / "bin" / "bindle-server"))
        server = importlib.util.module_from_spec(importlib.util.spec_from_loader("bindle_server", loader))
        loader.exec_module(server)
        self.assertIsNone(server.build_args("update", {}).push)
        self.assertIs(server.build_args("update", {"push": False}).push, False)
        self.assertIsNone(bindle.cli.build_parser().parse_args(["update"]).push)

    # Each notice must carry the offer: Claude makes it in any session, whether or not it has read /bindle.
    def test_every_update_notice_tells_claude_to_offer_the_update(self):
        from bindle import commands
        with mock.patch.dict(os.environ, {"BINDLE_UPDATE_CHECK": "on"}), \
                mock.patch.object(commands, "refresh_tags"), mock.patch.object(commands, "refresh_release_list"), \
                mock.patch.object(commands, "newer_release", return_value="99.0.0"), \
                mock.patch.object(commands, "listed_release", return_value="99.0.0"):
            self.assertIn("99.0.0 is available", commands.update_notes()[0])
            self.assertIn("Offer to update now", commands.update_notes()[0])
        b = self.make_bindle("acme")
        meta = json.loads((b / "bindle.json").read_text(encoding="utf-8"))
        meta["bindle_version"] = "99.0.0"
        (b / "bindle.json").write_text(json.dumps(meta), encoding="utf-8")
        self.run_cli("attach", b, self.folder(), "--writable")  # registers it, so the check finds it
        note = commands.update_notes()[0]
        self.assertIn("upgraded by a newer bindle elsewhere", note)
        self.assertIn("Offer to update now", note)

    # update --push sends every unpushed commit in the bindle, not only the upgrade's; a bare `git push` sent them
    # without the fetch and the secret check that every other push bindle makes goes through.
    def test_update_push_goes_through_the_secret_check(self):
        b = self.make_bindle("acme")
        remote = self.tmp / "acme.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(b), str(remote)], check=True)
        bindle.git(b, "remote", "add", "origin", str(remote))
        bindle.git(b, "push", "-q", "-u", "origin", "HEAD")
        head = bindle.git(remote, "rev-parse", "HEAD")
        with open(b / "rules.md", "a", encoding="utf-8") as f:
            f.write("api_key = abcdefghijklmnop1234\n")
        with open(b / "hooks/run", "a", encoding="utf-8") as f:
            f.write("# older\n")
        bindle.git(b, "commit", "-qam", "a key, and an older hook")
        code, out = self.run_cli("update", "--after-pull", "--push")
        self.assertEqual(code, 1, out)
        self.assertIn("acme: not pushed", out)
        self.assertEqual(bindle.git(remote, "rev-parse", "HEAD"), head)

    def rewrite_origin(self, origin):
        """The remote replaces its history (say, to scrub a file): same content, new commits, a retagged release."""
        g = lambda *a: subprocess.run(["git", "-C", str(origin), *a], check=True, capture_output=True)
        g("tag", "v1.0.0")
        g("checkout", "-q", "--orphan", "rewritten")
        g("commit", "-qm", "one, rewritten")
        g("branch", "-q", "-M", "rewritten", "master" if (origin / ".git/refs/heads/master").exists() else "main")
        g("tag", "-f", "v1.0.0")

    # A rewritten history upstream must not strand everyone's install: a clean clone with nothing unpushed follows it.
    def test_pull_follows_a_rewritten_remote_when_nothing_local_would_be_lost(self):
        from bindle import upgrade
        origin, clone = self.clone_pair()
        subprocess.run(["git", "-C", str(clone), "fetch", "-q", "--tags"], check=True)
        self.rewrite_origin(origin)
        upgrade.pull_bindle(clone)
        head = lambda r, ref="HEAD": subprocess.run(["git", "-C", str(r), "rev-parse", ref],
                                                   capture_output=True, text=True).stdout.strip()
        self.assertEqual(head(clone), head(origin))
        self.assertEqual(head(clone, "v1.0.0"), head(origin, "v1.0.0"))  # the release check sees the new tags

    # But a clone with its own unpushed commit is someone's work: a rewrite upstream must not reset it away.
    def test_pull_refuses_a_rewritten_remote_when_the_clone_has_unpushed_commits(self):
        from bindle import upgrade
        origin, clone = self.clone_pair()
        (clone / "f.txt").write_text("mine\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(clone), "commit", "-qam", "mine"], check=True)
        self.rewrite_origin(origin)
        with self.assertRaises(bindle.core.BindleError):
            upgrade.pull_bindle(clone)
        self.assertEqual((clone / "f.txt").read_text(encoding="utf-8"), "mine\n")

    # The first thing update says is whether bindle itself changed; buffered, it once came out after everything else.
    def test_update_reports_its_own_pull_before_the_upgrade_output(self):
        self.make_bindle("acme")
        script = ("import sys; sys.path.insert(0, sys.argv[1]); from bindle import upgrade, cli; "
                  "upgrade.pull_bindle = lambda repo: False; sys.exit(cli.main(['update']))")
        out = subprocess.run([sys.executable, "-c", script, str(bindle.BASE)], capture_output=True, text=True,
                             env=os.environ).stdout
        self.assertTrue(out.startswith("bindle: already up to date"), out)

    # Through the MCP tool, update's result is whatever reaches sys.stdout; the hand-over after the pull once wrote
    # to the process's own stdout instead, so the person saw one line and the rest went into the JSON-RPC stream.
    def test_update_output_all_reaches_a_captured_stdout(self):
        self.make_bindle("acme")
        script = ("import io, sys; sys.path.insert(0, sys.argv[1]); from bindle import upgrade, cli; "
                  "upgrade.pull_bindle = lambda repo: False; real, sys.stdout = sys.stdout, io.StringIO(); "
                  "code = cli.main(['update']); captured = sys.stdout.getvalue(); sys.stdout = real; "
                  "print('CAPTURED'); print(captured); sys.exit(code)")
        out = subprocess.run([sys.executable, "-c", script, str(bindle.BASE)], capture_output=True, text=True,
                             env=os.environ).stdout
        self.assertTrue(out.startswith("CAPTURED"), out)  # nothing leaked past the capture
        self.assertIn("acme:", out)  # the per-bindle upgrade lines are in the result

    # After the pull: the install is refreshed, every bindle is upgraded, and pushing stays the person's call
    # unless they pass --push.
    def test_after_the_pull_it_upgrades_every_bindle_and_pushes_only_when_asked(self):
        b = self.make_bindle("acme")
        remote = self.tmp / "acme.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(b), str(remote)], check=True)
        bindle.git(b, "remote", "add", "origin", str(remote))
        bindle.git(b, "push", "-q", "-u", "origin", "HEAD")
        with open(b / "hooks/run", "a", encoding="utf-8") as f:
            f.write("# older\n")
        bindle.git(b, "commit", "-qam", "older hook"); bindle.git(b, "push", "-q")
        head = bindle.git(remote, "rev-parse", "HEAD")
        code, out = self.run_cli("update", "--after-pull", "--no-push")
        self.assertEqual(code, 0, out)
        self.assertEqual((b / "hooks/run").read_bytes(), (bindle.TEMPLATE / "hooks/run").read_bytes())
        self.assertIn(f"git -C {b} push", out)
        self.assertEqual(bindle.git(remote, "rev-parse", "HEAD"), head)  # --no-push leaves the push to the person
        with open(b / "hooks/run", "a", encoding="utf-8") as f:
            f.write("# older again\n")
        bindle.git(b, "commit", "-qam", "older again")
        code, out = self.run_cli("update", "--after-pull", "--push")
        self.assertEqual(code, 0, out)
        self.assertEqual(bindle.git(remote, "rev-parse", "HEAD"), bindle.git(b, "rev-parse", "HEAD"))


class UpdatePullsFirstTest(InstallCase):
    """Two machines share a bindle. If each upgrades its own copy, they make competing commits of the same change and
    neither can pull the other's; so update pulls each bindle first and upgrades only one that's current."""

    def setUp(self):
        super().setUp()
        self.laptop = self.make_bindle("acme")
        self.remote = self.tmp / "acme.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(self.laptop), str(self.remote)], check=True)
        bindle.git(self.laptop, "remote", "add", "origin", str(self.remote))
        bindle.git(self.laptop, "push", "-q", "-u", "origin", "HEAD")
        with open(self.laptop / "hooks/run", "a", encoding="utf-8") as f:
            f.write("# older\n")
        bindle.git(self.laptop, "commit", "-qam", "older hook"); bindle.git(self.laptop, "push", "-q")
        self.pc_home = self.tmp / "pc-bindles"
        self.pc_home.mkdir()
        self.pc = self.pc_home / "acme"
        subprocess.run(["git", "clone", "-q", str(self.remote), str(self.pc)], check=True)

    def update_on_pc(self):
        os.environ["BINDLE_HOME"] = str(self.pc_home)
        try:
            return self.run_cli("update", "--after-pull", "--push")
        finally:
            os.environ["BINDLE_HOME"] = self.env["BINDLE_HOME"]

    # update read each bindle's version before pulling it, so an upgrade a newer bindle had just pushed looked like
    # an old bindle: this copy put its own older files back and pushed them to every machine.
    def test_update_doesnt_undo_an_upgrade_from_a_newer_bindle_that_the_pull_brought(self):
        meta = json.loads((self.laptop / "bindle.json").read_text(encoding="utf-8"))
        (self.laptop / "bindle.json").write_text(json.dumps({**meta, "bindle_version": "99.0.0"}), encoding="utf-8")
        with open(self.laptop / "hooks/run", "a", encoding="utf-8") as f:
            f.write("# from a newer bindle\n")
        bindle.git(self.laptop, "commit", "-qam", "Upgrade bindle files to bindle 99.0.0"); bindle.git(self.laptop, "push", "-q")
        code, out = self.update_on_pc()
        self.assertIn("newer than this copy", out)
        self.assertIn("# from a newer bindle", (self.pc / "hooks/run").read_text(encoding="utf-8"))
        self.assertEqual(bindle.git(self.remote, "rev-parse", "HEAD"), bindle.git(self.laptop, "rev-parse", "HEAD"))

    # One command should leave everything current: the plugin and a global bindle's user-scope install live in
    # Claude Code, not git, and were separate steps people forgot on their other machines.
    def test_update_also_updates_the_plugin_and_installs_a_global_bindles_plugin(self):
        craft = self.make_bindle("craft")
        (craft / "rules.md").write_text("A rule.\n", encoding="utf-8")
        self.run_cli("global", "craft")
        settings_file = self.home / ".claude" / "settings.json"
        settings = json.loads(settings_file.read_text(encoding="utf-8"))
        settings["enabledPlugins"].pop("craft@bindle-craft")  # as global left it before 0.37.0
        settings["enabledPlugins"]["bindle@bindle"] = True
        settings_file.write_text(json.dumps(settings), encoding="utf-8")
        code, out = self.run_cli("update", "--after-pull")
        self.assertEqual(code, 0, out)
        self.assertIn("plugin update bindle@bindle", self.log.read_text(encoding="utf-8"))
        self.assertTrue(json.loads(settings_file.read_text(encoding="utf-8"))["enabledPlugins"]["craft@bindle-craft"])
        self.assertIn("bindle machine", out)  # unnamed: update says how, since it can't pick a name

    def test_a_second_machine_takes_the_upgrade_instead_of_making_its_own(self):
        self.assertEqual(self.run_cli("update", "--after-pull", "--push")[0], 0)
        upgraded = bindle.git(self.remote, "rev-parse", "HEAD")
        code, out = self.update_on_pc()
        self.assertEqual(code, 0, out)
        self.assertEqual(bindle.git(self.pc, "rev-parse", "HEAD"), upgraded)
        self.assertEqual(bindle.git(self.remote, "rev-parse", "HEAD"), upgraded)  # no competing commit
        self.assertEqual((self.pc / "hooks/run").read_bytes(), (bindle.TEMPLATE / "hooks/run").read_bytes())

    def test_a_bindle_that_cant_be_brought_up_to_date_isnt_upgraded(self):
        self.run_cli("update", "--after-pull", "--push")
        (self.pc / "notes" / "pc.md").write_text("pc only\n", encoding="utf-8")
        bindle.git(self.pc, "add", "-A"); bindle.git(self.pc, "commit", "-qm", "pc note")  # diverged from the remote
        code, out = self.update_on_pc()
        self.assertEqual(code, 1)
        self.assertIn("acme: not upgraded", out)
        self.assertNotEqual((self.pc / "hooks/run").read_bytes(), (bindle.TEMPLATE / "hooks/run").read_bytes())

    # An uncommitted edit is someone's work in progress: a pull that would overwrite it must stop, leave it exactly
    # as it was, and skip the upgrade; an edit the pull doesn't touch is kept and doesn't block anything.
    def test_uncommitted_changes_are_kept_and_one_the_pull_would_overwrite_stops_the_upgrade(self):
        (self.laptop / "rules.md").write_text("Laptop rule.\n", encoding="utf-8")
        bindle.git(self.laptop, "commit", "-qam", "laptop rule"); bindle.git(self.laptop, "push", "-q")
        (self.pc / "rules.md").write_text("PC draft, not committed.\n", encoding="utf-8")
        code, out = self.update_on_pc()
        self.assertEqual(code, 1)
        self.assertIn("acme: not upgraded", out)
        self.assertEqual((self.pc / "rules.md").read_text(encoding="utf-8"), "PC draft, not committed.\n")
        (self.pc / "rules.md").write_text((self.laptop / "rules.md").read_text(encoding="utf-8"), encoding="utf-8")  # resolved by hand
        bindle.git(self.pc, "checkout", "-q", "--", "rules.md")
        (self.pc / "notes" / "draft.md").write_text("unrelated, not committed\n", encoding="utf-8")
        code, out = self.update_on_pc()
        self.assertEqual(code, 0, out)
        self.assertEqual((self.pc / "notes" / "draft.md").read_text(encoding="utf-8"), "unrelated, not committed\n")
        self.assertEqual((self.pc / "rules.md").read_text(encoding="utf-8"), "Laptop rule.\n")


class SessionCheckTest(InstallCase):
    """A session started in a repo inside a domain folder reads only that repo's settings; without a warning, its
    memories silently go to Claude Code's default folder instead of the domain's bindle."""

    def setUp(self):
        super().setUp()
        self.acme = self.make_bindle("acme")
        self.domain = self.folder("acme-work")
        for name in ("web", "api"):
            subprocess.run(["git", "init", "-q", str(self.domain / name)], check=True)
        self.run_cli("attach", self.acme, self.domain, "--writable")

    def user_settings(self):
        return json.loads((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"))

    def hook(self, cwd):
        """Runs the installed hook command the way Claude Code does: through bash, with the session's JSON on stdin."""
        command = self.user_settings()["hooks"]["SessionStart"][-1]["hooks"][0]["command"]
        return subprocess.run([git_bash(), "-c", command], input=json.dumps({"cwd": str(cwd)}),
                              capture_output=True, text=True, env=os.environ)

    # ~/.claude/settings.json is the person's own; bindle may add its one hook but must leave the rest exactly.
    def test_install_adds_one_hook_and_removing_it_leaves_everything_else(self):
        (self.home / ".claude").mkdir()
        mine = {"model": "opus", "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo mine"}]}]}}
        (self.home / ".claude" / "settings.json").write_text(json.dumps(mine), encoding="utf-8")
        self.run_cli("install", "--session-check")
        self.run_cli("install", "--session-check")  # again: still one
        groups = self.user_settings()["hooks"]["SessionStart"]
        self.assertEqual(len(groups), 2)
        self.assertEqual(groups[0], mine["hooks"]["SessionStart"][0])
        self.run_cli("install", "--no-session-check")
        self.assertEqual(self.user_settings(), mine)

    def test_plain_install_never_touches_user_settings(self):
        self.run_cli("install")
        self.assertFalse((self.home / ".claude" / "settings.json").exists())

    def test_the_hook_warns_in_a_repo_without_the_bindle_and_the_fix_quiets_it(self):
        self.run_cli("install", "--session-check")
        out = self.hook(self.domain / "web")
        self.assertEqual(out.returncode, 0, out.stderr)
        message = json.loads(out.stdout)["systemMessage"]
        self.assertIn("won't load acme", message)
        self.assertIn(f"bindle attach acme {self.domain / 'web'} --writable", message)
        self.run_cli("attach", "acme", self.domain / "web", "--writable")
        self.assertEqual(self.hook(self.domain / "web").stdout, "")

    # Folders outside any domain stay silent, or the warning becomes noise people learn to skip.
    def test_silent_outside_domains_in_the_domain_itself_and_after_detach(self):
        self.run_cli("install", "--session-check")
        self.run_cli("machine", "test-mac")  # an unnamed machine is asked for a name once; not what this test is about
        self.assertEqual(self.hook(self.folder("downloads")).stdout, "")
        self.assertEqual(self.hook(self.domain).stdout, "")
        self.run_cli("detach", "acme", self.domain)
        self.assertEqual(self.hook(self.domain / "web").stdout, "")

    # A hook that errors would show up in every session; a broken settings file is the person's to fix, not a crash.
    def test_a_broken_settings_file_keeps_the_hook_quiet(self):
        self.run_cli("install", "--session-check")
        (self.domain / "web" / ".claude").mkdir()
        (self.domain / "web" / ".claude" / "settings.local.json").write_text("{not json", encoding="utf-8")
        out = self.hook(self.domain / "web")
        self.assertEqual((out.returncode, out.stdout), (0, ""))

    # After `git pull` in bindle, every bindle keeps running its old hooks until upgraded; people forget that step.
    def test_every_session_names_bindles_due_for_an_upgrade_until_upgraded(self):
        self.run_cli("install", "--session-check")
        with open(self.acme / "hooks/run", "a", encoding="utf-8") as f:
            f.write("# older copy\n")
        message = json.loads(self.hook(self.folder("downloads")).stdout)["systemMessage"]
        self.assertIn("bindle: acme needs an upgrade.", message)
        self.assertIn("Offer to update now", message)  # Claude makes the offer in any session, /bindle read or not
        self.assertIn("`update` tool", message)
        self.run_cli("upgrade", "--all")
        self.assertEqual(self.hook(self.folder("downloads")).stdout, "")

    # Writable attaches made before domains were recorded are invisible to the check until attached again.
    def test_doctor_asks_for_a_reattach_when_the_domain_isnt_recorded(self):
        self.run_cli("install", "--session-check")
        registry = self.tmp / "bindles" / "registry.json"
        data = json.loads(registry.read_text(encoding="utf-8"))
        data.pop("domains")
        registry.write_text(json.dumps(data), encoding="utf-8")
        self.assertIn("doesn't know", self.run_cli("doctor", self.domain)[1])
        self.run_cli("attach", self.acme, self.domain, "--writable")
        self.assertNotIn("doesn't know", self.run_cli("doctor", self.domain)[1])


class OnboardingPromptTest(BindleTest):
    """A fresh user with no bindles gets a nudge toward /bindle:onboard; once any bindle exists, it's gone."""

    def test_session_check_offers_onboarding_when_no_bindles_exist(self):
        out = self.run_cli("session-check", self.folder())[1]
        self.assertIn("/bindle:onboard", out)

    def test_onboarding_line_disappears_once_a_bindle_exists(self):
        self.make_bindle("craft")
        out = self.run_cli("session-check", self.folder())[1]
        self.assertNotIn("/bindle:onboard", out)


if __name__ == "__main__":
    unittest.main()
