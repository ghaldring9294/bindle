"""Sync and a bindle's hooks. Shared fixture: tests/support.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import (  # noqa: E402
    bindle, BindleTest, git_bash, importlib, json, mock, os, shutil, subprocess, sys, time, unittest,
)


class SyncAllTest(BindleTest):
    # Several bindles, several remotes: one command should bring every one up to date and save every memory.
    def test_all_pulls_every_bindle_and_pushes_memories_only_where_sessions_write(self):
        roots = {"acme": self.tmp / "acme" / ".bindle", "craft": self.tmp / "bindles" / "craft"}
        self.run_cli("new", "acme", "--at", roots["acme"])
        self.run_cli("new", "craft", "--at", roots["craft"], "--writes", "explicit")
        for name, root in roots.items():
            remote = self.tmp / f"{name}-remote.git"
            bindle.git(self.tmp, "clone", "-q", "--bare", str(root), str(remote))
            bindle.git(root, "remote", "add", "origin", str(remote))
            bindle.git(root, "fetch", "-q", "origin")
            bindle.git(root, "branch", "-q", "-u", "origin/" + bindle.git(root, "rev-parse", "--abbrev-ref", "HEAD"))
            (root / "memory" / "fact.md").write_text("a fact\n", encoding="utf-8")
        code, out = self.run_cli("sync", "--all")
        self.assertEqual(code, 0, out)
        self.assertEqual(bindle.git(roots["acme"], "status", "--porcelain"), "")  # committed
        self.assertEqual(bindle.git(roots["acme"], "rev-list", "--count", "@{upstream}..HEAD"), "0")  # pushed
        self.assertIn("memory/fact.md", bindle.git(roots["craft"], "status", "--porcelain"))  # explicit: untouched

    # Craft is committed only on purpose (a promotion, a hand commit), and no folder writes to it, so nothing else
    # pushes it; a bare "pulled" once hid uncommitted edits there, so sync names them instead.
    def test_all_pushes_an_explicit_bindles_commits_and_names_its_uncommitted_edits(self):
        root = self.tmp / "bindles" / "craft"
        self.run_cli("new", "craft", "--at", root, "--writes", "explicit")
        remote = self.tmp / "craft-remote.git"
        bindle.git(self.tmp, "clone", "-q", "--bare", str(root), str(remote))
        bindle.git(root, "remote", "add", "origin", str(remote))
        bindle.git(root, "fetch", "-q", "origin")
        bindle.git(root, "branch", "-q", "-u", "origin/" + bindle.git(root, "rev-parse", "--abbrev-ref", "HEAD"))
        (root / "rules.md").write_text("Promoted rule.\n", encoding="utf-8")
        bindle.git(root, "commit", "-qam", "promoted")
        (root / "notes" / "spec.md").write_text("half done\n", encoding="utf-8")
        code, out = self.run_cli("sync", "--all")
        self.assertEqual(code, 0, out)
        self.assertEqual(bindle.git(root, "rev-list", "--count", "@{upstream}..HEAD"), "0")  # pushed
        self.assertIn("notes/spec.md", bindle.git(root, "status", "--porcelain"))  # never committed by sync
        self.assertIn("1 uncommitted change(s), not committed by sync; commit them on purpose", out)

    def test_all_and_a_folder_together_is_refused(self):
        self.assertEqual(self.run_cli("sync", "--all", self.folder())[0], 1)


# What every bindle carried before the hook code moved into bindle: its own bindle_hook.py, and a run that starts it.
OLD_RUN = """#!/usr/bin/env bash
here="$(cd "$(dirname "$0")" && pwd)"
for py in python3 python "py -3"; do
  if $py -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
    exec $py "$here/bindle_hook.py" "$@"
  fi
done
exit 0
"""


class ShimTest(BindleTest):
    """A bindle carries only hooks/run, which finds bindle on this machine (bindle.path in the bindles folder) and
    runs its hook code. So a new bindle release reaches every bindle without `bindle upgrade` in each."""

    def setUp(self):
        super().setUp()
        self.b, self.f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", self.b, self.f, "--writable")
        self.path_file = self.tmp / "bindles" / "bindle.path"

    def shim(self, command="session-start"):
        env = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(self.b), "CLAUDE_PROJECT_DIR": str(self.f)}
        return subprocess.run([git_bash(), (self.b / "hooks/run").as_posix(), command], env=env, capture_output=True, text=True)

    def make_old(self):
        """Turns the bindle into one made before the shim: its own copy of the hook code, and the old run."""
        shutil.copy(bindle.BASE / "bindle" / "hook.py", self.b / "hooks/bindle_hook.py")
        with open(self.b / "hooks/run", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(OLD_RUN)
        bindle.git(self.b, "add", "-A"); bindle.git(self.b, "commit", "-qm", "an old bindle")

    # If the shim can't find bindle or a working Python (`python3` may be missing or a stub on Windows), no
    # bindle's hooks run: no sync, no rules, no memory index, in every session.
    def test_the_shim_runs_the_installed_bindles_hook(self):
        self.assertEqual(self.path_file.read_text(encoding="utf-8"), bindle.BASE.as_posix() + "\n")
        out = self.shim()
        self.assertIn("is on and writable", out.stdout, out.stderr)

    # On a machine where bindle isn't installed (or its folder moved), a failing hook would put an error in every
    # session, and a silent one would leave the person wondering why memories stopped syncing.
    # Claude Code shows a hook's stderr nowhere when it exits 0, so the session start says it as a systemMessage,
    # which reaches the terminal: a machine that pulled an upgraded bindle before updating bindle would otherwise
    # lose rules, memory and sync without a word.
    def test_the_shim_says_so_and_exits_0_when_bindle_isnt_found(self):
        self.path_file.unlink()
        for case in ("missing", "stale"):
            out = self.shim()
            self.assertEqual(out.returncode, 0, case)
            said = json.loads(out.stdout)["systemMessage"]
            self.assertIn("didn't run", said, case)
            self.assertIn("because bindle wasn't found on this machine", said, case)
            self.assertIn("install or update bindle's plugin", said, case)
            for command in ("rules", "session-end"):  # once per session start is enough, and these show nothing
                out = self.shim(command)
                self.assertEqual((out.returncode, out.stdout), (0, ""), case)
                self.assertIn("because bindle wasn't found on this machine", out.stderr, case)
            self.path_file.write_text((self.tmp / "gone").as_posix() + "\n", encoding="utf-8")

    # bindle writes bindle.path under the home folder Python reports, %USERPROFILE% on Windows; bash's $HOME can
    # point elsewhere (a network home), and a launcher that looked only there would never find bindle.
    @unittest.skipUnless(os.name == "nt", "Windows: bash's HOME and Python's home folder can differ")
    def test_the_shim_looks_where_bindle_writes_when_bashs_home_is_elsewhere(self):
        home = self.tmp / "profile"
        (home / "bindles").mkdir(parents=True)
        shutil.copy(self.path_file, home / "bindles" / "bindle.path")
        env = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(self.b), "CLAUDE_PROJECT_DIR": str(self.f),
               "USERPROFILE": str(home), "HOME": str(self.tmp / "elsewhere")}
        del env["BINDLE_HOME"]
        out = subprocess.run([git_bash(), (self.b / "hooks/run").as_posix(), "session-start"], env=env, capture_output=True, text=True)
        self.assertNotIn("wasn't found", out.stdout + out.stderr)
        self.assertIn("is on and writable", out.stdout, out.stderr)

    # A bindle that kept its old copy of the hook code would run that copy forever, missing every later fix;
    # one upgrade must swap it for the shim.
    def test_upgrade_removes_an_old_bindles_hook_copy_and_installs_the_shim(self):
        self.make_old()
        code, out = self.run_cli("upgrade", self.b)
        self.assertEqual(code, 0, out)
        self.assertIn("remove hooks/bindle_hook.py", out)
        self.assertFalse((self.b / "hooks/bindle_hook.py").exists())
        self.assertEqual((self.b / "hooks/run").read_bytes(), (bindle.TEMPLATE / "hooks/run").read_bytes())
        self.assertEqual(bindle.git(self.b, "status", "--porcelain"), "")  # committed, so sync carries it to other machines
        self.assertIn("is on and writable", self.shim().stdout)

    # Someone working on bindle runs its CLI from a clone. If that repointed bindle.path, every bindle's hooks would
    # run the half-finished clone; only the installed copy (the session check) may say where bindle is.
    def test_only_the_installed_copy_repoints_a_valid_bindle_path(self):
        installed = self.tmp / "installed-bindle"
        installed.mkdir()
        self.path_file.write_text(installed.as_posix() + "\n", encoding="utf-8")
        self.run_cli("list")
        self.run_cli("doctor", self.f)
        self.assertEqual(self.path_file.read_text(encoding="utf-8"), installed.as_posix() + "\n")
        self.run_cli("session-check", self.f, "--hook")
        self.assertEqual(self.path_file.read_text(encoding="utf-8"), bindle.BASE.as_posix() + "\n")

    # After the plugin updates, its old folder is deleted: a bindle.path left naming it would stop every hook
    # until the next session check, so any command repairs it.
    def test_any_command_repairs_a_missing_or_stale_bindle_path(self):
        for content in (None, (self.tmp / "gone").as_posix() + "\n"):
            if content is None:
                self.path_file.unlink()
            else:
                self.path_file.write_text(content, encoding="utf-8")
            self.run_cli("list")
            self.assertEqual(self.path_file.read_text(encoding="utf-8"), bindle.BASE.as_posix() + "\n")

    # Bindles are upgraded one at a time, and some sit on other machines for weeks: until then, a bindle with its
    # own copy of the hook code must keep loading and syncing, even where bindle.path doesn't exist.
    def test_a_bindle_not_yet_upgraded_still_works(self):
        self.make_old()
        self.path_file.unlink()
        out = self.shim()
        self.assertIn("is on and writable", out.stdout, out.stderr)
        _, out = self.run_cli("doctor", self.f)
        self.assertIn("bindle upgrade acme", out)


    # Claude Code reads a hook's output as UTF-8. Windows wrote it in the machine's code page: a dash arrived
    # garbled, and an arrow raised an error that left the session with no rules or memory index at all.
    def test_rules_and_memory_reach_the_session_as_utf8(self):
        (self.b / "rules.md").write_text("Rule: prefer A \u2192 B \u2014 always \u2713\n", encoding="utf-8")
        (self.b / "memory" / "MEMORY.md").write_text("- [fact](fact.md) \u2014 an arrow \u2192 here\n", encoding="utf-8")
        reader = self.folder("reader")  # read-only there, so the session start prints the memory index itself
        self.run_cli("attach", self.b, reader)
        env = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(self.b), "CLAUDE_PROJECT_DIR": str(reader)}
        env.pop("PYTHONUTF8", None); env.pop("PYTHONIOENCODING", None)
        for command, expected in (("rules", "A \u2192 B \u2014 always \u2713"), ("session-start", "\u2014 an arrow \u2192 here")):
            out = subprocess.run([git_bash(), (self.b / "hooks/run").as_posix(), command], env=env, capture_output=True)
            self.assertIn(expected, out.stdout.decode("utf-8"), out.stderr)

    # A hook must never break a session: without git on its PATH it has nothing to do, and a traceback with a
    # failing exit code would show as a hook error at every session start.
    def test_the_hook_exits_0_when_git_isnt_on_its_path(self):
        env = {k: v for k, v in os.environ.items() if k.upper() not in ("PATH",)}
        env.update({"PATH": str(self.tmp), "CLAUDE_PLUGIN_ROOT": str(self.b), "CLAUDE_PROJECT_DIR": str(self.f)})
        out = subprocess.run([sys.executable, str(bindle.BASE / "bin" / "bindle-hook"), "session-start"], env=env, capture_output=True, text=True)
        self.assertEqual((out.returncode, out.stderr), (0, ""))

    # A push cut off by the hook's time limit was logged as "offline", which nobody is told about: the commits
    # never left and nothing said so. The fetch just before it worked, so it's a slow push, and a problem.
    def test_a_push_cut_off_by_the_time_limit_is_a_problem_not_offline(self):
        h = bindle.core.hooks()
        remote = self.tmp / "acme.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(self.b), str(remote)], check=True)
        bindle.git(self.b, "remote", "add", "origin", str(remote))
        bindle.git(self.b, "push", "-q", "-u", "origin", "HEAD")
        hook = remote / "hooks" / "pre-receive"
        with open(hook, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("#!/bin/sh\nsleep 20\n")
        os.chmod(hook, 0o755)
        (self.b / "notes" / "n.md").write_text("a note\n", encoding="utf-8")
        bindle.git(self.b, "add", "-A"); bindle.git(self.b, "commit", "-qm", "a note")
        log = h.Log(self.b)
        with mock.patch.object(h, "NETWORK_TIMEOUT", 4):
            h.push_leftovers(self.b, log)
        self.assertIn("didn't finish within 4 seconds", " ".join(log.lines))
        self.assertTrue(h.last_run_problems(self.b), log.lines)
        self.assertEqual(bindle.core.unhurried().NETWORK_TIMEOUT, h.COMMAND_NETWORK_TIMEOUT)  # what bindle sync waits


class MemoryHookTest(BindleTest):
    """Runs the real hook script: it decides whether a session sees this bindle's memory twice."""

    def run_hook(self, b, folder):
        return self.run_bindle_hook(b, folder, "session-start").stdout

    def test_prints_the_index_where_the_bindle_is_read_only(self):
        b, f = self.make_bindle("personal"), self.folder()
        (b / "memory/MEMORY.md").write_text("- [Fact](fact.md) — a personal fact\n", encoding="utf-8")
        self.run_cli("attach", b, f)
        out = self.run_hook(b, f)
        self.assertIn("Memory index from the personal bindle", out)
        self.assertIn("read-only in this folder", out)
        self.assertIn("a personal fact", out)

    # A note sent from another domain is useless if nobody notices it when work returns to this one.
    def test_mentions_inbox_notes_where_the_bindle_is_writable(self):
        b, f = self.make_bindle("personal"), self.folder()
        (b / "notes").mkdir(exist_ok=True)
        (b / "notes/inbox.md").write_text("# Inbox\n\n## 2026-11-22 · from acme · invoice\n\nSend it.\n", encoding="utf-8")
        self.run_cli("attach", b, f, "--writable")
        out = json.loads(self.run_hook(b, f))
        # Hook text reaches only Claude, which can't speak before the person does; the systemMessage is what they see.
        self.assertIn("1 note(s) from other domains waiting", out["systemMessage"])
        self.assertIn("has 1 note(s) sent from other domains", out["hookSpecificOutput"]["additionalContext"])
        self.assertIn("Bindle personal is on and writable", out["hookSpecificOutput"]["additionalContext"])
        (b / "notes/inbox.md").write_text("# Inbox\n", encoding="utf-8")
        self.assertNotIn("sent from other domains", self.run_hook(b, f))

    # A domain may keep its own working inbox (ideas, to-dos) in notes/inbox.md: its headings aren't notes from other
    # domains, and a count that says they are cries wolf every session until nobody reads it.
    def test_counts_only_notes_promotion_sent_not_the_domains_own_headings(self):
        b, f = self.make_bindle("canon"), self.folder()
        (b / "notes").mkdir(exist_ok=True)
        own = "# Inbox\n\n## Triage rule\n\nx\n\n## To do\n\n## Ideas\n\n## From Claude\n\ny\n"
        (b / "notes/inbox.md").write_text(own, encoding="utf-8")
        self.run_cli("attach", b, f, "--writable")
        self.assertNotIn("sent from other domains", self.run_hook(b, f))
        (b / "notes/inbox.md").write_text(own + "\n## 2026-12-07 · from acme · invoice\n\nSend it.\n", encoding="utf-8")
        self.assertIn("has 1 note(s) sent from other domains", self.run_hook(b, f))

    # Someone says "add this to my personal bindle too"; without a pointer to promotion, Claude may just write
    # into that bindle's folder, skipping the private-terms and secret checks.
    def test_writable_text_points_requests_for_other_bindles_at_promotion(self):
        b, f = self.make_bindle("personal"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        out = self.run_hook(b, f)
        self.assertIn("/bindle:promote", out)
        self.assertIn("never write into another bindle's folder directly", out)

    # Where it's writable, Claude Code loads the index itself; printing it again would duplicate it.
    def test_says_writable_without_repeating_the_index(self):
        b, f = self.make_bindle("personal"), self.folder()
        (b / "memory/MEMORY.md").write_text("- [Fact](fact.md) — a personal fact\n", encoding="utf-8")
        self.run_cli("attach", b, f, "--writable")
        out = self.run_hook(b, f)
        self.assertIn("Bindle personal is on and writable", out)
        self.assertIn("projects/<project>/", out)
        self.assertNotIn("a personal fact", out)

    # Notes aren't loaded; the session only needs to know where they are, and only where the bindle is writable.
    def test_points_to_notes_where_writable(self):
        b, f = self.make_bindle("acme"), self.folder()
        (b / "notes/README.md").write_text("# Notes\n", encoding="utf-8")
        self.run_cli("attach", b, f, "--writable")
        out = self.run_hook(b, f)
        self.assertIn("Notes for this domain are in", out)
        self.assertIn(str(Path("notes") / "README.md"), out)
        g = self.folder("elsewhere")
        self.run_cli("attach", b, g)
        self.assertNotIn("Notes for this domain", self.run_hook(b, g))

    # Without sync, notes are committed by hand; work left uncommitted is lost if the machine is.
    def test_reminds_about_uncommitted_notes_where_writable(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        (b / "notes/todo.md").write_text("draft\n", encoding="utf-8")
        out = self.run_hook(b, f)
        self.assertIn("1 uncommitted change(s) (1 in notes)", out)

    # With sync on, memory/ commits itself at session end; reminding about it would be noise.
    def test_doesnt_count_what_sync_commits(self):
        b, f = self.make_bindle("acme"), self.folder()
        meta = json.loads((b / "bindle.json").read_text(encoding="utf-8")); meta["sync"] = True
        (b / "bindle.json").write_text(json.dumps(meta), encoding="utf-8"); bindle.git(b, "commit", "-qam", "sync on")
        self.run_cli("attach", b, f, "--writable")
        (b / "memory/fact.md").write_text("x\n", encoding="utf-8")
        self.assertNotIn("uncommitted", self.run_hook(b, f))
        (b / "rules.md").write_text("a rule\n", encoding="utf-8")
        self.assertIn("1 uncommitted change(s)", self.run_hook(b, f))

    def test_no_reminder_when_everything_is_committed(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        self.assertNotIn("uncommitted", self.run_hook(b, f))

    # Without sync, notes are committed by hand, so a secret could ride along with `git add -A`; flag it first.
    def test_flags_a_secret_in_an_uncommitted_note(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        (b / "notes/logins.md").write_text("password: abcdefghijklmnopqrstuvwx\n", encoding="utf-8")
        self.assertIn("notes/logins.md may hold a secret", self.run_hook(b, f))

    def test_says_nothing_about_notes_when_there_are_none(self):
        b, f = self.make_bindle("acme"), self.folder()
        self.run_cli("attach", b, f, "--writable")
        self.assertNotIn("Notes for this domain", self.run_hook(b, f))

    # An agent has to know not to edit a read-only bindle even before it holds any memories.
    def test_tells_the_session_a_read_only_bindle_is_off_limits(self):
        b, f = self.make_bindle("personal"), self.folder()
        self.run_cli("attach", b, f)
        out = self.run_hook(b, f)
        self.assertIn("read-only in this folder", out)
        self.assertIn("don't edit its files", out)
        self.assertNotIn("Memory index", out)


class SyncTest(BindleTest):
    """Two clones of one bare repo stand in for two machines sharing a bindle."""

    def setUp(self):
        super().setUp()
        b = self.make_bindle_with("personal", "--sync")
        self.remote = self.tmp / "remote.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(b), str(self.remote)], check=True)
        subprocess.run(["git", "-C", str(b), "remote", "add", "origin", str(self.remote)], check=True)
        subprocess.run(["git", "-C", str(b), "fetch", "-q", "origin"], check=True)
        subprocess.run(["git", "-C", str(b), "branch", "-q", "-u", "origin/" + self.branch(b)], check=True)
        self.laptop = b
        self.desktop = self.tmp / "desktop-personal"
        subprocess.run(["git", "clone", "-q", str(self.remote), str(self.desktop)], check=True)
        self.laptop_folder, self.desktop_folder = self.folder("laptop"), self.folder("desktop")
        self.run_cli("attach", self.laptop, self.laptop_folder, "--writable")
        self.run_cli("attach", self.desktop, self.desktop_folder, "--writable")

    def make_bindle_with(self, name, *flags):
        code, out = self.run_cli("new", name, "--at", self.tmp / f"bindle-{name}", *flags)
        self.assertEqual(code, 0, out)
        return self.tmp / f"bindle-{name}"

    def branch(self, repo):
        return bindle.git(repo, "rev-parse", "--abbrev-ref", "HEAD")

    def hook(self, bindle_root, folder, script):
        return self.run_bindle_hook(bindle_root, folder, script.replace(".sh", ""))

    # Several sessions start at once (two terminals, a session and its resume). Each used to commit, rebase and
    # push the same bindle side by side: git's index lock failed some, and the person saw sync problems for nothing.
    def test_sessions_starting_at_once_sync_without_problems(self):
        (self.laptop / "memory/fact.md").write_text("ion cannon ready\n", encoding="utf-8")
        bindle.core.write_bindle_path(always=True)
        env = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(self.laptop), "CLAUDE_PROJECT_DIR": str(self.laptop_folder)}
        procs = [subprocess.Popen([git_bash(), (self.laptop / "hooks/run").as_posix(), "session-start"], env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8") for _ in range(4)]
        outs = [p.communicate()[0] for p in procs]
        self.assertEqual([o for o in outs if "problem" in o], [])
        self.assertEqual(bindle.core.hooks().last_run_problems(self.laptop), [])
        self.assertIn("memory/fact.md", bindle.git(self.remote, "ls-tree", "-r", "--name-only", "HEAD"))
        self.assertEqual(bindle.git(self.laptop, "status", "--porcelain"), "")

    # A hook must never hold up a session: while a promotion or another session holds the bindle, sync skips
    # and says so in the sync log, and the next session start catches up.
    def test_a_session_start_skips_sync_while_the_bindle_is_being_changed(self):
        (self.laptop / "memory/fact.md").write_text("ion cannon ready\n", encoding="utf-8")
        h = bindle.core.hooks()
        with h.locked(self.laptop):
            started = time.time()
            self.assertEqual(self.hook(self.laptop, self.laptop_folder, "session-start.sh").returncode, 0)
            self.assertLess(time.time() - started, 15)
        self.assertNotIn("memory/fact.md", bindle.git(self.remote, "ls-tree", "-r", "--name-only", "HEAD"))
        self.assertIn("sync skipped this time", h.git_path(self.laptop, "bindle-sync.log").read_text(encoding="utf-8"))
        self.assertEqual(h.last_run_problems(self.laptop), [])
        self.hook(self.laptop, self.laptop_folder, "session-start.sh")
        self.assertIn("memory/fact.md", bindle.git(self.remote, "ls-tree", "-r", "--name-only", "HEAD"))

    # A command is something the person asked for, so it waits for the lock and then refuses with the reason,
    # leaving the bindle untouched, where a hook would skip quietly.
    def test_an_upgrade_refuses_while_the_bindle_is_being_changed(self):
        h = bindle.core.hooks()
        with open(self.laptop / "hooks/run", "a", encoding="utf-8") as f:
            f.write("# drifted\n")
        wait, h.LOCK_WAIT = h.LOCK_WAIT, 0.2
        try:
            with h.locked(self.laptop):
                code, out = self.run_cli("upgrade", self.laptop)
        finally:
            h.LOCK_WAIT = wait
        self.assertNotEqual(code, 0)
        self.assertIn("is changing", out)
        self.assertIn("# drifted", (self.laptop / "hooks/run").read_text(encoding="utf-8"))

    # The point of sync: a memory saved on one machine is there at the next session on the other.
    def test_a_memory_saved_on_one_machine_reaches_the_other(self):
        (self.laptop / "memory/fact.md").write_text("ion cannon ready\n", encoding="utf-8")
        self.assertEqual(self.hook(self.laptop, self.laptop_folder, "session-end.sh").returncode, 0)
        self.hook(self.desktop, self.desktop_folder, "session-start.sh")
        self.assertEqual((self.desktop / "memory/fact.md").read_text(encoding="utf-8"), "ion cannon ready\n")

    # A pushed secret can't be taken back, so a suspicious memory is never committed; but one false match
    # mustn't stop every other memory from syncing, and the person has to hear about it.
    def test_holds_back_a_memory_that_looks_like_a_secret_and_syncs_the_rest(self):
        (self.laptop / "memory/oops.md").write_text("api_key: abcdefghijklmnopqrstuvwx123456\n", encoding="utf-8")
        (self.laptop / "memory/fact.md").write_text("ion cannon ready\n", encoding="utf-8")
        self.assertEqual(self.hook(self.laptop, self.laptop_folder, "session-end.sh").returncode, 0)
        pushed = bindle.git(self.remote, "ls-tree", "-r", "--name-only", "HEAD")
        self.assertIn("memory/fact.md", pushed)
        self.assertNotIn("memory/oops.md", pushed)
        start = json.loads(self.hook(self.laptop, self.laptop_folder, "session-start.sh").stdout)
        self.assertIn("held back, may hold a secret: memory/oops.md", start["systemMessage"])
        code, out = self.run_cli("doctor", self.laptop_folder)
        self.assertEqual(code, 1)
        self.assertIn("memory/oops.md may hold a secret", out)

    # Project memories are where most memories go; they must travel like the rest, under the same secret check,
    # and a secret committed by hand (as the session start suggests for other files) must still never be pushed.
    def test_project_memories_sync_and_a_committed_secret_is_never_pushed(self):
        (self.laptop / "projects/web").mkdir(parents=True)
        (self.laptop / "projects/web/rate-limit.md").write_text("100 requests a minute\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        self.hook(self.desktop, self.desktop_folder, "session-start.sh")
        self.assertEqual((self.desktop / "projects/web/rate-limit.md").read_text(encoding="utf-8"), "100 requests a minute\n")
        (self.laptop / "projects/web/deploy.md").write_text("api_key = sk_live_abcdefghijklmnopqrstuvwx\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        self.assertIn("projects/web/deploy.md", self.run_cli("doctor", self.laptop_folder)[1])
        bindle.git(self.laptop, "add", "-A"); bindle.git(self.laptop, "commit", "-qm", "by hand")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        self.assertNotIn("deploy.md", bindle.git(self.remote, "log", "--name-only", "--format="))

    # Nearly every session edits MEMORY.md; an unstaged edit once parsed as "emory/MEMORY.md" and stopped all sync.
    def test_an_edited_memory_index_syncs_with_new_memories(self):
        with open(self.laptop / "memory/MEMORY.md", "a", encoding="utf-8") as f:
            f.write("- [Fact](fact.md) — a fact\n")
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        pushed = bindle.git(self.remote, "show", "HEAD:memory/MEMORY.md")
        self.assertIn("a fact", pushed)
        self.assertIn("memory/fact.md", bindle.git(self.remote, "ls-tree", "-r", "--name-only", "HEAD"))

    # Moving memories into a project folder by hand (`git mv`) stages their deletion; `git add` of those paths
    # failed the whole commit, so no memory synced until someone committed by hand (a real session, 2026-11-30).
    def test_memories_moved_or_removed_with_git_still_sync(self):
        for name in ("moved.md", "gone.md"):
            (self.laptop / "memory" / name).write_text(name + "\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        (self.laptop / "projects/web").mkdir(parents=True)
        bindle.git(self.laptop, "mv", "memory/moved.md", "projects/web/moved.md")
        bindle.git(self.laptop, "rm", "-q", "memory/gone.md")
        (self.laptop / "memory/new.md").write_text("new\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        pushed = bindle.git(self.remote, "ls-tree", "-r", "--name-only", "HEAD")
        self.assertIn("projects/web/moved.md", pushed)
        self.assertIn("memory/new.md", pushed)
        self.assertNotIn("memory/moved.md", pushed)
        self.assertNotIn("memory/gone.md", pushed)
        self.assertEqual(bindle.git(self.laptop, "status", "--porcelain", "--", "memory", "projects"), "")

    # Removing a secret in a later commit doesn't take it out of history; pushing both commits would leak it.
    def test_a_secret_committed_then_removed_is_never_pushed(self):
        head = bindle.git(self.remote, "rev-parse", "HEAD")
        (self.laptop / "skills/deploy.md").write_text("key AKIAABCDEFGHIJKLMNOP\n", encoding="utf-8")
        bindle.git(self.laptop, "add", "-A"); bindle.git(self.laptop, "commit", "-qm", "oops")
        (self.laptop / "skills/deploy.md").write_text("key in the vault\n", encoding="utf-8")
        bindle.git(self.laptop, "commit", "-qam", "fixed")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        self.assertEqual(bindle.git(self.remote, "rev-parse", "HEAD"), head)
        code, out = self.run_cli("doctor", self.laptop_folder)
        self.assertEqual(code, 1)
        self.assertIn("skills/deploy.md", out)
        self.assertIn("reset --soft", out)  # the way out, since nothing else will unblock the push

    # A run that fails early and then pulls ends its log with "pulled"; doctor must still see the failure.
    def test_doctor_reports_a_problem_from_earlier_in_the_last_run(self):
        (self.laptop / "memory/oops.md").write_text("api_key: abcdefghijklmnopqrstuvwx123456\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-start.sh")
        code, out = self.run_cli("doctor", self.laptop_folder)
        self.assertIn("held back, may hold a secret: memory/oops.md", out)

    # An uncommitted skill the remote didn't touch mustn't stop memories syncing between machines.
    def test_an_unrelated_uncommitted_skill_doesnt_stall_sync(self):
        (self.desktop / "memory/from-desktop.md").write_text("d\n", encoding="utf-8")
        self.hook(self.desktop, self.desktop_folder, "session-end.sh")
        (self.laptop / "skills/draft.md").write_text("v1\n", encoding="utf-8")
        bindle.git(self.laptop, "add", "-A"); bindle.git(self.laptop, "commit", "-qm", "draft")
        (self.laptop / "skills/draft.md").write_text("still editing\n", encoding="utf-8")  # tracked, uncommitted
        (self.laptop / "memory/from-laptop.md").write_text("l\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        tree = bindle.git(self.remote, "ls-tree", "-r", "--name-only", "HEAD")
        self.assertIn("memory/from-laptop.md", tree)
        self.assertIn("memory/from-desktop.md", tree)
        self.assertEqual((self.laptop / "skills/draft.md").read_text(encoding="utf-8"), "still editing\n")
        self.assertEqual(bindle.git(self.laptop, "stash", "list"), "")

    # Being offline is normal; flagging it at every session start would teach people to ignore the real ones.
    def test_offline_is_not_reported_as_a_problem(self):
        subprocess.run(["git", "-C", str(self.laptop), "remote", "set-url", "origin", "http://127.0.0.1:9/remote.git"], check=True)
        out = self.hook(self.laptop, self.laptop_folder, "session-start.sh").stdout
        self.assertNotIn("problem", out)

    # A timed-out pull once left git and its ssh child running, able to finish later and hold ref locks.
    def test_a_timed_out_network_call_leaves_nothing_running(self):
        if os.name == "nt":
            self.skipTest("POSIX process groups")
        pidfile, script = self.tmp / "ssh.pid", self.tmp / "slow-ssh.sh"
        script.write_text(f"#!/bin/sh\necho $$ > '{pidfile.as_posix()}'\nsleep 30\n", encoding="utf-8")
        script.chmod(0o755)
        subprocess.run(["git", "-C", str(self.laptop), "config", "core.sshCommand", f"sh '{script.as_posix()}'"], check=True)
        subprocess.run(["git", "-C", str(self.laptop), "remote", "set-url", "origin", "ssh://nobody@127.0.0.1/remote.git"], check=True)
        hook = bindle.core.hooks()
        r = hook.git(self.laptop, "pull", "-q", "--ff-only", network=True)
        self.assertEqual(r.returncode, 124)
        pid = int(pidfile.read_text(encoding="utf-8"))
        import time
        time.sleep(0.5)
        with self.assertRaises(OSError):
            os.kill(pid, 0)

    # Autostash once left conflict markers in an uncommitted file and stalled sync for good, silently.
    def test_never_rebases_over_uncommitted_files_and_says_why_it_stopped(self):
        (self.laptop / "skills/plan.md").write_text("v1\n", encoding="utf-8")
        bindle.git(self.laptop, "add", "-A"); bindle.git(self.laptop, "commit", "-qm", "plan")
        bindle.git(self.laptop, "push", "-q")
        self.hook(self.desktop, self.desktop_folder, "session-start.sh")
        (self.desktop / "skills/plan.md").write_text("desktop\n", encoding="utf-8")
        bindle.git(self.desktop, "commit", "-qam", "desktop plan"); bindle.git(self.desktop, "push", "-q")
        (self.laptop / "skills/plan.md").write_text("laptop\n", encoding="utf-8")  # uncommitted
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        self.assertEqual((self.laptop / "skills/plan.md").read_text(encoding="utf-8"), "laptop\n")
        self.assertEqual(bindle.git(self.laptop, "stash", "list"), "")
        code, out = self.run_cli("doctor", self.laptop_folder)
        self.assertEqual(code, 1)
        self.assertIn("the last sync didn't finish", out)

    # A read-only bindle is someone's shared work; a session elsewhere must never push its unfinished commits.
    def test_a_read_only_bindle_is_pulled_but_never_pushed(self):
        f = self.folder("work")
        self.run_cli("attach", self.desktop, f)
        (self.desktop / "skills/wip.md").write_text("do not push\n", encoding="utf-8")
        bindle.git(self.desktop, "add", "-A"); bindle.git(self.desktop, "commit", "-qm", "WIP")
        head = bindle.git(self.remote, "rev-parse", "HEAD")
        self.hook(self.desktop, f, "session-start.sh")
        self.assertEqual(bindle.git(self.remote, "rev-parse", "HEAD"), head)

    # Offline is not a conflict; a wrong log sends people hunting for a conflict that isn't there.
    # A moved or deleted remote isn't "offline": memories would stop leaving this machine with nothing said.
    # Session end can't show anything, so the next session start does.
    def test_a_missing_remote_is_a_problem_shown_at_the_next_start_not_a_conflict(self):
        subprocess.run(["git", "-C", str(self.laptop), "remote", "set-url", "origin", str(self.tmp / "gone.git")], check=True)
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        last = bindle.core.last_sync(self.laptop)
        self.assertIn("problem:", last)
        self.assertNotIn("conflict", last)
        start = json.loads(self.hook(self.laptop, self.laptop_folder, "session-start.sh").stdout)
        self.assertIn("does not appear to be a git repository", start["systemMessage"])

    # A rebase at session end can bring in someone's hook change; session end can't say so, so the next start must.
    def test_code_a_session_end_brought_in_is_shown_at_the_next_start(self):
        (self.desktop / "hooks/extra.sh").write_text("echo hi\n", encoding="utf-8")
        bindle.git(self.desktop, "add", "-A"); bindle.git(self.desktop, "commit", "-qm", "hook"); bindle.git(self.desktop, "push", "-q")
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        self.assertTrue((self.laptop / "hooks/extra.sh").exists())  # the rebase brought it in
        start = json.loads(self.hook(self.laptop, self.laptop_folder, "session-start.sh").stdout)
        self.assertIn("at the last session's end", start["systemMessage"])
        self.assertIn("hooks/extra.sh", start["systemMessage"])

    # A revoked key says "Could not read from remote" too; filing it as offline hid it for good.
    def test_a_rejected_key_is_a_problem_not_offline(self):
        script = self.tmp / "denied-ssh.sh"
        script.write_text("#!/bin/sh\necho 'git@host: Permission denied (publickey).' >&2\nexit 255\n", encoding="utf-8")
        script.chmod(0o755)
        subprocess.run(["git", "-C", str(self.laptop), "config", "core.sshCommand", f"sh '{script.as_posix()}'"], check=True)
        subprocess.run(["git", "-C", str(self.laptop), "remote", "set-url", "origin", "ssh://git@127.0.0.1/remote.git"], check=True)
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        self.assertIn("problem:", bindle.core.last_sync(self.laptop))

    # The secret check once parsed diff headers, so a common diff setting, a binary file, an odd file name or a
    # merge commit each let a secret through. It must read what's committed, however git is configured.
    def test_the_outgoing_secret_check_doesnt_depend_on_diff_settings_or_file_shapes(self):
        hook = bindle.core.hooks()
        secret = "api_key = abcdefghijklmnop1234\n"
        cases = {"memory/plain.md": secret.encode(), "memory/bin.md": b"\0" + secret.encode(),
                 "memory/wéird name.md": secret.encode()}
        if os.name != "nt":  # Windows doesn't allow " in a file name
            cases['memory/we"ird name.md'] = secret.encode()
        subprocess.run(["git", "-C", str(self.laptop), "config", "diff.noprefix", "true"], check=True)
        for rel, data in cases.items():
            head = bindle.git(self.laptop, "rev-parse", "HEAD")
            (self.laptop / rel).write_bytes(data)
            bindle.git(self.laptop, "add", "-A"); bindle.git(self.laptop, "commit", "-qm", "add")
            self.assertEqual(hook.outgoing_secret_hits(self.laptop), [rel], rel)
            bindle.git(self.laptop, "reset", "-q", "--hard", head)
        bindle.git(self.laptop, "checkout", "-qb", "side")
        (self.laptop / "memory/side.md").write_text("fine\n", encoding="utf-8")
        bindle.git(self.laptop, "add", "-A"); bindle.git(self.laptop, "commit", "-qm", "side")
        bindle.git(self.laptop, "checkout", "-q", "-")
        bindle.git(self.laptop, "merge", "-q", "--no-commit", "--no-ff", "side")
        (self.laptop / "memory/merged.md").write_text(secret, encoding="utf-8")
        bindle.git(self.laptop, "add", "-A"); bindle.git(self.laptop, "commit", "-qm", "merge")
        self.assertIn("memory/merged.md", hook.outgoing_secret_hits(self.laptop))

    # The hook's own pattern list once looked like a credential, so every upgrade blocked all memory sync.
    def test_an_upgrade_then_a_session_end_still_pushes_memories(self):
        (self.laptop / "hooks/run").write_text("# an older hook\n", encoding="utf-8")
        bindle.git(self.laptop, "commit", "-qam", "older hook"); bindle.git(self.laptop, "push", "-q")
        self.run_cli("upgrade", self.laptop)
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        self.assertIn("memory/fact.md", bindle.git(self.remote, "ls-tree", "-r", "--name-only", "HEAD"))

    # Merging in the remote, or editing a file that already had a secret-like line on the remote, adds nothing
    # new; blocking the push for it would stop every memory over something already there.
    def test_only_content_the_remote_doesnt_have_is_checked(self):
        hook = bindle.core.hooks()
        (self.desktop / "notes/example.md").write_text("example token = abcdefghijklmnop1234\n", encoding="utf-8")
        bindle.git(self.desktop, "add", "-A"); bindle.git(self.desktop, "commit", "-qm", "example"); bindle.git(self.desktop, "push", "-q")
        (self.laptop / "memory/local.md").write_text("local\n", encoding="utf-8")
        bindle.git(self.laptop, "add", "-A"); bindle.git(self.laptop, "commit", "-qm", "local")
        bindle.git(self.laptop, "pull", "-q", "--no-rebase", "--no-edit")  # a merge commit bringing the remote's file in
        self.assertEqual(hook.outgoing_secret_hits(self.laptop), [])
        bindle.git(self.laptop, "push", "-q")
        with open(self.laptop / "notes/example.md", "a", encoding="utf-8") as f:
            f.write("a harmless second line\n")
        bindle.git(self.laptop, "commit", "-qam", "edit")
        self.assertEqual(hook.outgoing_secret_hits(self.laptop), [])

    # Rewriting the remote's history is how a leaked secret is removed; another machine's sync must not replay
    # the old commits onto it and push the secret back.
    def test_a_rewritten_remote_doesnt_get_old_commits_replayed(self):
        (self.laptop / "notes/leak.md").write_text("pasted by mistake\n", encoding="utf-8")
        bindle.git(self.laptop, "add", "-A"); bindle.git(self.laptop, "commit", "-qm", "oops"); bindle.git(self.laptop, "push", "-q")
        self.hook(self.desktop, self.desktop_folder, "session-start.sh")
        self.assertTrue((self.desktop / "notes/leak.md").exists())
        bindle.git(self.laptop, "reset", "-q", "--hard", "HEAD~1"); bindle.git(self.laptop, "push", "-q", "--force")
        (self.desktop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        for step in ("session-end.sh", "session-start.sh", "session-end.sh", "session-start.sh"):  # not just once
            self.hook(self.desktop, self.desktop_folder, step)
            self.assertNotIn("leak.md", bindle.git(self.remote, "ls-tree", "-r", "--name-only", "HEAD"), step)
        self.assertIn("history was rewritten", " ".join(bindle.core.last_run_problems(self.desktop)))

    # The same with nothing of this copy's own to push: the removed commit mustn't pass as local work.
    def test_a_rewritten_remote_stays_clean_when_this_copy_has_nothing_to_push(self):
        (self.laptop / "notes/leak.md").write_text("pasted by mistake\n", encoding="utf-8")
        bindle.git(self.laptop, "add", "-A"); bindle.git(self.laptop, "commit", "-qm", "oops"); bindle.git(self.laptop, "push", "-q")
        self.hook(self.desktop, self.desktop_folder, "session-start.sh")
        bindle.git(self.laptop, "reset", "-q", "--hard", "HEAD~1"); bindle.git(self.laptop, "push", "-q", "--force")
        for step in ("session-start.sh", "session-start.sh", "session-end.sh"):
            self.hook(self.desktop, self.desktop_folder, step)
            self.assertNotIn("leak.md", bindle.git(self.remote, "ls-tree", "-r", "--name-only", "HEAD"), step)
        self.assertIn("history was rewritten", " ".join(bindle.core.last_run_problems(self.desktop)))

    # "Offline" that lasts (a blocked port, a broken proxy) would otherwise keep memories on one machine silently.
    def test_doctor_warns_when_commits_havent_left_for_a_day(self):
        subprocess.run(["git", "-C", str(self.laptop), "remote", "set-url", "origin", "http://127.0.0.1:9/remote.git"], check=True)
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        bindle.git(self.laptop, "add", "-A")
        subprocess.run(["git", "-C", str(self.laptop), "commit", "-qm", "old"], check=True,
                       env={**os.environ, "GIT_COMMITTER_DATE": "2000-01-01T00:00:00"})
        code, out = self.run_cli("doctor", self.laptop_folder)
        self.assertIn("haven't reached the remote for over a day", out)

    # A rename by the remote once hid an overlap, so autostash left conflict markers in a file.
    def test_an_uncommitted_edit_to_a_file_the_remote_renamed_stops_sync_cleanly(self):
        (self.laptop / "skills/a.md").write_text("one\ntwo\nthree\nfour\n", encoding="utf-8")
        bindle.git(self.laptop, "add", "-A"); bindle.git(self.laptop, "commit", "-qm", "a"); bindle.git(self.laptop, "push", "-q")
        self.hook(self.desktop, self.desktop_folder, "session-start.sh")
        bindle.git(self.desktop, "mv", "skills/a.md", "skills/b.md")
        (self.desktop / "skills/b.md").write_text("one\nTWO desktop\nthree\nfour\n", encoding="utf-8")
        bindle.git(self.desktop, "commit", "-qam", "rename"); bindle.git(self.desktop, "push", "-q")
        (self.laptop / "skills/a.md").write_text("one\nTWO laptop\nthree\nfour\n", encoding="utf-8")  # uncommitted
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        self.assertEqual(bindle.git(self.laptop, "stash", "list"), "")
        self.assertFalse((self.laptop / "skills/b.md").exists() and "<<<<<<<" in (self.laptop / "skills/b.md").read_text(encoding="utf-8"))
        self.assertEqual((self.laptop / "skills/a.md").read_text(encoding="utf-8"), "one\nTWO laptop\nthree\nfour\n")
        self.assertIn("problem:", bindle.core.last_sync(self.laptop))

    # A hook error once started a fresh log run, hiding that run's earlier problems from doctor.
    def test_a_hook_error_is_reported_in_its_own_run(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("hook_under_test", bindle.BASE / "bindle" / "hook.py")
        hook = importlib.util.module_from_spec(spec); spec.loader.exec_module(hook)
        def broken(root, log):
            log.say("first step failed", problem=True)
            raise RuntimeError("boom")
        hook.sync_push = broken
        saved = {k: os.environ.get(k) for k in ("CLAUDE_PLUGIN_ROOT", "CLAUDE_PROJECT_DIR")}
        os.environ.update({"CLAUDE_PLUGIN_ROOT": str(self.laptop), "CLAUDE_PROJECT_DIR": str(self.laptop_folder)})
        try:
            self.assertEqual(hook.main(["hook", "session-end"]), 0)
        finally:
            for k, v in saved.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        problems = bindle.core.last_run_problems(self.laptop)
        self.assertIn("first step failed", problems)
        self.assertTrue(any("boom" in p for p in problems))

    # A stalled network (captive portal, half-up VPN) must not eat the session start's context.
    def test_a_stalled_remote_cant_hold_up_the_session_start(self):
        import socket, threading, time
        server = socket.socket(); server.bind(("127.0.0.1", 0)); server.listen(5)
        held = []
        def hold():  # accept connections and never answer
            try:
                while True:
                    held.append(server.accept())
            except OSError:
                pass
        threading.Thread(target=hold, daemon=True).start()
        url = f"http://127.0.0.1:{server.getsockname()[1]}/remote.git"
        subprocess.run(["git", "-C", str(self.laptop), "remote", "set-url", "origin", url], check=True)
        started = time.time()
        out = self.hook(self.laptop, self.laptop_folder, "session-start.sh").stdout
        self.assertLess(time.time() - started, 15)
        self.assertIn("is on and writable", out)
        server.close()
        for conn, _ in held:
            conn.close()

    # Two accounts on one machine is usually a per-repo core.sshCommand; overriding it makes sync fail.
    def test_a_repos_own_ssh_command_is_used(self):
        marker, script = self.tmp / "ssh-used", self.tmp / "fake-ssh.sh"
        script.write_text(f"#!/bin/sh\ntouch '{marker.as_posix()}'\nexit 1\n", encoding="utf-8")
        script.chmod(0o755)
        subprocess.run(["git", "-C", str(self.laptop), "config", "core.sshCommand", f"sh '{script.as_posix()}'"], check=True)
        subprocess.run(["git", "-C", str(self.laptop), "remote", "set-url", "origin", "ssh://nobody@127.0.0.1/remote.git"], check=True)
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k != "GIT_SSH_COMMAND"}
        self.run_bindle_hook(self.laptop, self.laptop_folder, "session-end", env=env)
        self.assertTrue(marker.exists())

    # The outbox syncs too, so items prepared on one machine can be collected on another.
    def test_outbox_changes_sync_with_memories(self):
        (self.laptop / "outbox/item").mkdir(parents=True)
        (self.laptop / "outbox/item/memory.md").write_text("general lesson\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        self.assertIn("outbox/item/memory.md", bindle.git(self.remote, "log", "--name-only", "--format="))

    # Both machines add a memory between syncs, so both append to MEMORY.md; the union merge keeps both lines
    # instead of stopping the rebase and leaving one machine's memory unpushed.
    def test_index_lines_added_on_two_machines_both_survive(self):
        for root, folder, n in ((self.laptop, self.laptop_folder, "a"), (self.desktop, self.desktop_folder, "b")):
            (root / f"memory/{n}.md").write_text(f"{n}\n", encoding="utf-8")
            with open(root / "memory/MEMORY.md", "a", encoding="utf-8") as f:
                f.write(f"- [{n}]({n}.md) — from {n}\n")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        self.hook(self.desktop, self.desktop_folder, "session-end.sh")
        self.hook(self.laptop, self.laptop_folder, "session-start.sh")
        index = (self.laptop / "memory/MEMORY.md").read_text(encoding="utf-8")
        self.assertIn("from a", index)
        self.assertIn("from b", index)
        self.assertEqual(bindle.git(self.desktop, "rev-list", "--count", "@{upstream}..HEAD"), "0")

    # Skills and rules are deliberate commits; auto-sync must not ship half-finished work.
    def test_commits_only_memory(self):
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        (self.laptop / "skills/draft.md").write_text("half done\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        self.assertIn("skills/draft.md", bindle.git(self.laptop, "status", "--porcelain"))
        self.assertNotIn("draft.md", bindle.git(self.remote, "log", "--name-only", "--format="))

    # A task note edited on one machine must reach the others without a hand commit; scratch stays machine-local.
    def test_commits_and_pushes_notes_but_not_scratch(self):
        (self.laptop / "notes/todo.md").write_text("- next step\n", encoding="utf-8")
        (self.laptop / "notes/scratch/dump.txt").write_text("throwaway\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        pushed = bindle.git(self.remote, "log", "--name-only", "--format=")
        self.assertIn("notes/todo.md", pushed)
        self.assertNotIn("dump.txt", pushed)
        self.assertEqual(bindle.git(self.laptop, "status", "--porcelain"), "")

    # A note is where a pasted credential is most likely; sync holds it back like a memory and syncs the rest.
    def test_holds_back_a_note_that_looks_like_a_secret(self):
        (self.laptop / "notes/logins.md").write_text("password: abcdefghijklmnopqrstuvwx\n", encoding="utf-8")
        (self.laptop / "notes/todo.md").write_text("- next step\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        pushed = bindle.git(self.remote, "log", "--name-only", "--format=")
        self.assertIn("notes/todo.md", pushed)
        self.assertNotIn("logins.md", pushed)
        code, out = self.run_cli("doctor", self.laptop_folder)
        self.assertIn("notes/logins.md may hold a secret", out)

    # A session only writes to its writable bindle, so a read-only one has nothing of its own to push.
    def test_session_end_does_nothing_where_the_bindle_is_read_only(self):
        f = self.folder("elsewhere")
        self.run_cli("attach", self.laptop, f)
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        self.hook(self.laptop, f, "session-end.sh")
        self.assertIn("memory/fact.md", bindle.git(self.laptop, "status", "--porcelain"))

    def test_does_nothing_when_sync_is_off(self):
        meta = json.loads((self.laptop / "bindle.json").read_text(encoding="utf-8"))
        meta["sync"] = False
        (self.laptop / "bindle.json").write_text(json.dumps(meta), encoding="utf-8")
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        self.assertIn("memory/fact.md", bindle.git(self.laptop, "status", "--porcelain"))

    # Offline or unreachable remotes must never fail or block a session.
    def test_an_unreachable_remote_never_fails_the_hooks(self):
        subprocess.run(["git", "-C", str(self.laptop), "remote", "set-url", "origin", str(self.tmp / "gone.git")], check=True)
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        end = self.hook(self.laptop, self.laptop_folder, "session-end.sh")
        start = self.hook(self.laptop, self.laptop_folder, "session-start.sh")
        self.assertEqual((end.returncode, start.returncode), (0, 0))
        self.assertNotIn("Traceback", end.stderr + start.stderr)
        self.assertIn("1 commit(s) not pushed", self.run_cli("doctor", self.laptop_folder)[1])

    # A session killed before SessionEnd leaves commits behind; the next start pushes them.
    def test_session_start_pushes_leftover_commits(self):
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        bindle.git(self.laptop, "add", "-A")
        bindle.git(self.laptop, "commit", "-q", "-m", "left behind")
        self.hook(self.laptop, self.laptop_folder, "session-start.sh")
        self.assertIn("left behind", bindle.git(self.remote, "log", "--format=%s"))

    # Closing the Claude app can skip SessionEnd; the next session start must not leave those memories behind.
    def test_session_start_commits_memories_a_skipped_session_end_left(self):
        (self.laptop / "memory/loose.md").write_text("written, never committed\n", encoding="utf-8")
        self.hook(self.laptop, self.laptop_folder, "session-start.sh")
        self.assertEqual(bindle.git(self.laptop, "status", "--porcelain"), "")
        self.assertIn("memory/loose.md", bindle.git(self.remote, "log", "--name-only", "--format="))

    def test_bindle_sync_does_the_same_by_hand_even_with_sync_off(self):
        meta = json.loads((self.laptop / "bindle.json").read_text(encoding="utf-8"))
        meta["sync"] = False
        (self.laptop / "bindle.json").write_text(json.dumps(meta), encoding="utf-8")
        bindle.git(self.laptop, "commit", "-qam", "sync off")
        (self.laptop / "memory/fact.md").write_text("x\n", encoding="utf-8")
        code, out = self.run_cli("sync", self.laptop_folder)
        self.assertEqual(code, 0)
        self.assertIn("pushed", out)
        self.assertIn("memory/fact.md", bindle.git(self.remote, "log", "--name-only", "--format="))


class GlobalSyncTest(BindleTest):
    """A global bindle's rules load in every folder, but its own hook (and so its pull) runs only where it's
    attached. The session check, which runs in every session, keeps it current and pushes its commits, but never
    commits to it. Since 0.37.0 global also installs its plugin at user scope, so its own hook runs everywhere; these
    tests cover a bindle made global before that (imports only), which the session check still keeps current."""

    def setUp(self):
        super().setUp()
        code, out = self.run_cli("new", "craft", "--at", self.tmp / "bindles" / "craft", "--sync", "--writes", "explicit")
        self.assertEqual(code, 0, out)
        self.craft = self.tmp / "bindles" / "craft"
        self.remote = self.tmp / "craft.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(self.craft), str(self.remote)], check=True)
        branch = bindle.git(self.craft, "rev-parse", "--abbrev-ref", "HEAD")
        subprocess.run(["git", "-C", str(self.craft), "remote", "add", "origin", str(self.remote)], check=True)
        subprocess.run(["git", "-C", str(self.craft), "fetch", "-q", "origin"], check=True)
        subprocess.run(["git", "-C", str(self.craft), "branch", "-q", "-u", f"origin/{branch}"], check=True)
        self.other = self.tmp / "other-machine"
        subprocess.run(["git", "clone", "-q", str(self.remote), str(self.other)], check=True)
        self.run_cli("global", "craft")
        self.user_settings = self.tmp / "claude-config" / "settings.json"
        settings = json.loads(self.user_settings.read_text(encoding="utf-8"))
        settings["enabledPlugins"].pop("craft@bindle-craft")  # as global left it before 0.37.0
        self.user_settings.write_text(json.dumps(settings), encoding="utf-8")
        self.elsewhere = self.folder("elsewhere")

    def push_rule_from_the_other_machine(self, text):
        (self.other / "rules.md").write_text(text, encoding="utf-8")
        bindle.git(self.other, "commit", "-qam", "new rule")
        bindle.git(self.other, "push", "-q")

    # Without this, a rule added on one machine never reaches the others' sessions until someone pulls by hand.
    def test_a_session_anywhere_pulls_a_global_bindle(self):
        self.push_rule_from_the_other_machine("Write tests first.\n")
        self.run_cli("session-check", self.elsewhere)
        self.assertEqual((self.craft / "rules.md").read_text(encoding="utf-8"), "Write tests first.\n")

    # An explicit-writes bindle is never anyone's writable bindle: the session check must never commit to it,
    # and must say so in the terminal, so a half-done edit isn't mistaken for synced.
    def test_the_session_check_never_commits_and_names_uncommitted_edits(self):
        head, remote_head = bindle.git(self.craft, "rev-parse", "HEAD"), bindle.git(self.remote, "rev-parse", "HEAD")
        (self.craft / "memory" / "draft.md").write_text("half done\n", encoding="utf-8")
        out = self.run_cli("session-check", self.elsewhere)[1]
        self.assertEqual(bindle.git(self.craft, "rev-parse", "HEAD"), head)
        self.assertEqual(bindle.git(self.remote, "rev-parse", "HEAD"), remote_head)
        self.assertIn("craft (global) sync problem: 1 uncommitted change(s), not committed by sync", out)

    # A promotion into craft commits but can't push; without this it reaches no other machine until pushed by hand.
    def test_the_session_check_pushes_commits_already_made(self):
        (self.craft / "rules.md").write_text("Promoted rule.\n", encoding="utf-8")
        bindle.git(self.craft, "commit", "-qam", "promoted")
        self.run_cli("session-check", self.elsewhere)
        self.assertEqual(bindle.git(self.remote, "rev-parse", "HEAD"), bindle.git(self.craft, "rev-parse", "HEAD"))

    # A pull that fails leaves old rules in every session; the person must see it in the terminal.
    def test_a_failed_pull_is_shown(self):
        self.push_rule_from_the_other_machine("Remote rule.\n")
        (self.craft / "rules.md").write_text("Local rule.\n", encoding="utf-8")
        bindle.git(self.craft, "commit", "-qam", "local")  # diverged: a fast-forward is impossible
        out = self.run_cli("session-check", self.elsewhere)[1]
        self.assertIn("craft (global) sync problem", out)

    # With sync off nothing pulls it, so the person has to hear that the rules every session follows are stale.
    def test_a_global_bindle_with_sync_off_that_is_behind_is_named(self):
        meta = json.loads((self.craft / "bindle.json").read_text(encoding="utf-8"))
        meta["sync"] = False
        (self.craft / "bindle.json").write_text(json.dumps(meta), encoding="utf-8")
        bindle.git(self.craft, "commit", "-qam", "sync off")
        bindle.git(self.craft, "push", "-q")
        bindle.git(self.other, "pull", "-q")
        self.push_rule_from_the_other_machine("Newer.\n")
        bindle.git(self.craft, "fetch", "-q")
        out = self.run_cli("session-check", self.elsewhere)[1]
        self.assertIn("craft (global) is 1 commit(s) behind", out)
        self.assertIn("behind its remote", self.run_cli("doctor", self.elsewhere)[1])

    # The next session start pushes it, so "nothing pushes it" would send the person to push by hand for no reason.
    def test_doctor_doesnt_call_a_fresh_promotion_stranded(self):
        (self.craft / "rules.md").write_text("Promoted rule.\n", encoding="utf-8")
        bindle.git(self.craft, "commit", "-qam", "promoted")
        self.assertNotIn("no session pushes it", self.run_cli("doctor", self.elsewhere)[1])

    # Once its plugin is on everywhere, its own hook pulls it in every session; both hooks start together, so a
    # second pull from the session check would fight it over git's lock.
    def test_a_global_bindle_whose_plugin_is_on_everywhere_is_left_to_its_own_hook(self):
        self.run_cli("global", "craft")  # installs the plugin at user scope
        self.push_rule_from_the_other_machine("Not yet.\n")
        self.run_cli("session-check", self.elsewhere)
        self.assertNotEqual((self.craft / "rules.md").read_text(encoding="utf-8"), "Not yet.\n")

    # Where it's attached, the session check leaves it to its own hook, which must push promoted commits too.
    def test_its_own_hook_pushes_commits_where_it_is_attached(self):
        self.run_cli("attach", "craft", self.elsewhere)
        (self.craft / "rules.md").write_text("Promoted rule.\n", encoding="utf-8")
        bindle.git(self.craft, "commit", "-qam", "promoted")
        self.run_bindle_hook(self.craft, self.elsewhere, "session-start")
        self.assertEqual(bindle.git(self.remote, "rev-parse", "HEAD"), bindle.git(self.craft, "rev-parse", "HEAD"))

    # Where it's attached, its own hook pulls it in the same session; two pulls at once would fight over git's lock.
    def test_a_global_bindle_attached_here_is_left_to_its_own_hook(self):
        self.run_cli("attach", "craft", self.elsewhere)
        self.push_rule_from_the_other_machine("Not yet.\n")
        self.run_cli("session-check", self.elsewhere)
        self.assertNotEqual((self.craft / "rules.md").read_text(encoding="utf-8"), "Not yet.\n")


if __name__ == "__main__":
    unittest.main()
