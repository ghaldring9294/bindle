"""Promotion, private terms, leaks and the secret check. Shared fixture: tests/support.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import (  # noqa: E402
    bindle, BindleTest, HERE, json, mock, os, subprocess, time, unittest,
)


class SecretShapesTest(unittest.TestCase):
    # The check runs in a 20s session-start hook; one long line (a hash, a minified blob) once took 40s.
    def test_a_long_line_is_checked_quickly(self):
        import time
        hook = bindle.core.hooks()
        started = time.time()
        hook.looks_secret("A" * 40000)
        self.assertLess(time.time() - started, 1)

    # A file saved as UTF-16 hid any secret in it from a byte-oriented check.
    def test_a_utf16_file_is_checked_like_any_other(self):
        hook = bindle.core.hooks()
        self.assertTrue(hook.looks_secret(hook.as_text("api_key = abcdefghijklmnop1234".encode("utf-16"))))


class TemplateSecretTest(BindleTest):
    # Sync's secret check reads every file a push sends, bindle's own included; a template file that looked like
    # a credential would block sync for everyone after each upgrade.
    def test_no_template_file_looks_like_a_secret(self):
        hook = bindle.core.hooks()
        for f in bindle.TEMPLATE.rglob("*"):
            if f.is_file() and "__pycache__" not in f.parts:
                self.assertFalse(hook.looks_secret(f.read_bytes().decode("utf-8", errors="ignore")), f)


class PromotionTest(BindleTest):
    """Material crosses between bindles only as reviewed, general text, through the source's outbox."""

    def setUp(self):
        super().setUp()
        self.acme = self.make_bindle("acme")
        self.personal = self.make_bindle("personal")
        (self.acme / "private-terms.txt").write_text("# terms\nAcme\nACME-\nwidgetd\n", encoding="utf-8")
        bindle.git(self.acme, "commit", "-qam", "terms")
        self.draft = self.tmp / "draft.md"
        self.draft.write_text("---\nname: small-prs\ndescription: keep PRs small\ntype: feedback\nboundary: craft\n---\nKeep PRs small.\n", encoding="utf-8")

    def add(self, *extra):
        return self.run_cli("outbox", "add", self.acme, self.draft, "--name", "small-prs", "--description", "keep PRs small", *extra)

    def test_an_approved_memory_reaches_the_target_with_an_index_line(self):
        self.assertEqual(self.add()[0], 0)
        code, out = self.run_cli("collect", self.acme, "--into", self.personal, "--items", "small-prs")
        self.assertEqual(code, 0, out)
        self.assertIn("Keep PRs small.", (self.personal / "memory/small-prs.md").read_text(encoding="utf-8"))
        self.assertIn("(small-prs.md) — keep PRs small", (self.personal / "memory/MEMORY.md").read_text(encoding="utf-8"))
        self.assertFalse((self.acme / "outbox/small-prs").exists())  # delivered: the outbox holds only what's waiting
        self.assertEqual(bindle.git(self.personal, "status", "--porcelain"), "")
        self.assertEqual(bindle.git(self.acme, "status", "--porcelain"), "")

    # Claude sends several promote calls in one turn. Unserialized, each read the memory index and wrote it back
    # (index lines lost) and raced for git's index lock (changes left uncommitted, "commit by hand").
    def test_promotions_at_once_all_land_and_commit(self):
        procs = []
        for i in range(4):
            draft = self.tmp / f"m{i}.md"
            draft.write_text(f"---\nname: m{i}\ndescription: d\ntype: feedback\n---\nGeneral {i}.\n", encoding="utf-8")
            procs.append(subprocess.Popen([sys.executable, str(HERE.parent / "bin" / "bindle"), "promote", str(self.acme), str(draft),
                                           "--into", str(self.personal), "--name", f"m{i}", "--description", "d"],
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8"))
        for p in procs:
            out = p.communicate()[0]
            self.assertEqual(p.returncode, 0, out)
            self.assertNotIn("Not committed", out)
        index = (self.personal / "memory/MEMORY.md").read_text(encoding="utf-8")
        self.assertEqual([i for i in range(4) if f"(m{i}.md)" not in index], [])
        self.assertEqual(bindle.git(self.personal, "status", "--porcelain"), "")

    # A promotion killed mid-way leaves its lock behind; that must not block every later promotion.
    def test_a_lock_left_by_a_killed_run_is_taken_over(self):
        lock = bindle.core.hooks().git_path(self.personal, "bindle.lock")
        lock.write_text("", encoding="utf-8")
        old = time.time() - bindle.core.hooks().LOCK_STALE - 1
        os.utime(lock, (old, old))
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs")
        self.assertEqual(code, 0, out)
        self.assertFalse(lock.exists())

    # A git folder this user can't write to (another owner, a read-only mount) must end as "busy" within the wait,
    # not spin until the hook's timeout or hang a command for good.
    def test_a_lock_that_cant_be_made_gives_up_within_the_wait(self):
        h = bindle.core.hooks()
        started = time.time()
        with mock.patch.object(h.os, "open", side_effect=PermissionError("denied")):
            with self.assertRaises(h.Busy):
                with h.locked(self.personal, wait=0.3):
                    self.fail("held a lock that was never made")
        self.assertLess(time.time() - started, 10)

    # A run paused past the stale time (a laptop asleep) has its lock taken over; when it wakes and finishes, it
    # must not delete the lock of the run that now holds the bindle.
    def test_a_run_releases_only_its_own_lock(self):
        h = bindle.core.hooks()
        lock = h.git_path(self.personal, "bindle.lock")
        with h.locked(self.personal):
            lock.write_text("another run", encoding="utf-8")  # taken over meanwhile
        self.assertEqual(lock.read_text(encoding="utf-8"), "another run")

    # Found busy after the target was written, the items would be delivered and still in the outbox, and the next
    # collect would deliver a note twice.
    def test_collect_delivers_nothing_while_the_source_is_being_changed(self):
        self.assertEqual(self.add()[0], 0)
        h = bindle.core.hooks()
        with h.locked(self.acme), mock.patch.object(h, "LOCK_WAIT", 0.3):
            code, out = self.run_cli("collect", self.acme, "--into", self.personal, "--items", "small-prs")
        self.assertNotEqual(code, 0, out)
        self.assertFalse((self.personal / "memory/small-prs.md").exists(), out)
        self.assertTrue((self.acme / "outbox/small-prs").exists())
        self.assertEqual(self.run_cli("collect", self.acme, "--into", self.personal, "--items", "small-prs")[0], 0)

    # Windows drops a trailing dot from a file name and treats CON, NUL and the like as devices, so ".git./config"
    # passed the protected-path checks as a name of its own and then replaced the target's git config.
    def test_a_file_name_windows_would_read_as_a_protected_one_is_refused(self):
        before = (self.personal / ".git/config").read_bytes(), (self.personal / "bindle.json").read_bytes()
        for name in (".git./config", "bindle.json.", "hooks./run", ".mcp.json.", "nul", "memory/con.md", "memory./x.md"):
            code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", name,
                                     "--kind", "file", "--replace")
            self.assertNotEqual(code, 0, f"{name}: {out}")
        self.assertEqual(((self.personal / ".git/config").read_bytes(), (self.personal / "bindle.json").read_bytes()), before)
        self.assertFalse((self.personal / ".mcp.json").exists())

    # Windows tools save UTF-16 (PowerShell's > does), and read as UTF-8 it matches nothing: the draft would pass
    # the leak check and the secret check with the domain's name and a key in it.
    def test_a_utf16_draft_is_read_as_text_by_the_leak_and_secret_checks(self):
        self.draft.write_bytes("Acme is the client.\napi_key = abcdefghijklmnop1234\n".encode("utf-16"))
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "client")
        self.assertNotEqual(code, 0, out)
        self.assertIn("Acme", out)
        self.assertIn("possible secret", out)
        self.assertFalse((self.personal / "memory/client.md").exists())

    # PowerShell 5.1 writes a byte-order mark; read as part of the first term, it made that term match nothing.
    def test_a_byte_order_mark_in_the_terms_file_doesnt_disable_the_first_term(self):
        (self.acme / "private-terms.txt").write_bytes(b"\xef\xbb\xbfAcme\n")
        self.draft.write_text("Acme is the client.\n", encoding="utf-8")
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "client")
        self.assertNotEqual(code, 0, out)
        self.assertIn("Acme", out)

    # Collected items pile up otherwise; they're already in the target and in git history.
    # Before 0.14, collect left delivered items in the outbox marked "collected"; clean removes those.
    def test_clean_removes_collected_items_and_keeps_waiting_ones(self):
        self.add()
        item = self.acme / "outbox/small-prs/item.json"
        item.write_text(json.dumps({**json.loads(item.read_text(encoding="utf-8")), "status": "collected", "collected_into": ["personal"]}), encoding="utf-8")
        bindle.git(self.acme, "commit", "-qam", "an item collected by an older bindle")
        self.draft.write_text("Name things for what they do.\n", encoding="utf-8")
        self.run_cli("outbox", "add", self.acme, self.draft, "--name", "naming")
        self.assertIn("would remove small-prs", self.run_cli("outbox", "clean", self.acme, "--dry-run")[1])
        self.assertTrue((self.acme / "outbox/small-prs").exists())
        code, out = self.run_cli("outbox", "clean", self.acme)
        self.assertEqual(code, 0, out)
        self.assertFalse((self.acme / "outbox/small-prs").exists())
        self.assertTrue((self.acme / "outbox/naming").exists())  # not collected yet: still waiting
        self.assertNotIn("outbox/small-prs", bindle.git(self.acme, "status", "--porcelain"))  # removal committed

    # Approving isn't final: a person who changes their mind needs a way to drop an item before it's collected.
    def test_remove_drops_a_named_item_even_if_not_collected(self):
        self.add()
        code, out = self.run_cli("outbox", "remove", self.acme, "--items", "small-prs")
        self.assertEqual(code, 0, out)
        self.assertFalse((self.acme / "outbox/small-prs").exists())
        self.assertNotIn("outbox/", bindle.git(self.acme, "status", "--porcelain"))

    def test_remove_refuses_an_unknown_item_and_removes_nothing(self):
        self.add()
        code, out = self.run_cli("outbox", "remove", self.acme, "--items", "small-prs,typo")
        self.assertEqual(code, 1)
        self.assertIn("no item typo", out)
        self.assertTrue((self.acme / "outbox/small-prs").exists())

    # With several domains, what's waiting to be promoted is spread over many outboxes; one view finds it.
    def test_list_all_shows_every_outbox_with_items(self):
        globex = self.tmp / "globex" / ".bindle"
        self.run_cli("new", "globex", "--at", globex)  # registered
        self.run_cli("outbox", "add", globex, self.draft, "--name", "small-prs")
        self.run_cli("new", "craft", "--at", self.tmp / "bindles" / "craft")  # empty outbox: not shown
        code, out = self.run_cli("outbox", "list", "--all")
        self.assertEqual(code, 0, out)
        self.assertIn("globex (", out)
        self.assertIn("small-prs: memory, approved", out)
        self.assertNotIn("craft", out)

    # Naming an item that hasn't reached its target yet must not delete the only reviewed copy.
    def test_clean_refuses_a_named_item_not_yet_collected(self):
        self.add()
        code, out = self.run_cli("outbox", "clean", self.acme, "--items", "small-prs")
        self.assertEqual(code, 1)
        self.assertIn("hasn't been collected", out)
        self.assertTrue((self.acme / "outbox/small-prs").exists())

    # Promotion is one step when the target is here: approve, and it's in the other bindle.
    def test_promote_places_the_draft_in_the_target_in_one_step(self):
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal,
                                 "--name", "small-prs", "--description", "keep PRs small")
        self.assertEqual(code, 0, out)
        self.assertIn("Keep PRs small.", (self.personal / "memory/small-prs.md").read_text(encoding="utf-8"))
        self.assertIn("(small-prs.md) — keep PRs small", (self.personal / "memory/MEMORY.md").read_text(encoding="utf-8"))
        self.assertEqual(bindle.git(self.personal, "status", "--porcelain"), "")  # committed in the target
        self.assertFalse((self.acme / "outbox/small-prs").exists())  # nothing left waiting
        self.assertEqual(bindle.git(self.acme, "status", "--porcelain"), "")  # source untouched

    # A reminder for another domain belongs in its notes, not its memory, and must not replace earlier ones.
    def test_a_note_is_appended_to_the_targets_inbox_with_where_it_came_from(self):
        note = self.tmp / "note.md"
        for slug, text in (("invoice", "Send the March invoice.\n"), ("call-back", "Call back about the renewal.\n")):
            note.write_text(text, encoding="utf-8")
            code, out = self.run_cli("promote", self.acme, note, "--into", self.personal, "--kind", "note", "--name", slug)
            self.assertEqual(code, 0, out)
        inbox = (self.personal / "notes/inbox.md").read_text(encoding="utf-8")
        self.assertEqual(inbox.count("## "), 2)
        self.assertEqual(bindle.core.hooks().inbox_notes(self.personal), 2)  # the session start counts what promote wrote
        self.assertIn("from acme · invoice", inbox)
        self.assertIn("Send the March invoice.", inbox)
        self.assertIn("Call back about the renewal.", inbox)
        self.assertNotIn("invoice", (self.personal / "memory/MEMORY.md").read_text(encoding="utf-8") if (self.personal / "memory/MEMORY.md").exists() else "")
        self.assertEqual(bindle.git(self.personal, "status", "--porcelain"), "")

    # A note is text written in the source's session, so it's the likeliest way for the source's specifics to leak.
    def test_a_note_naming_the_source_domain_is_refused(self):
        note = self.tmp / "note.md"
        note.write_text("Tell them how widgetd does retries.\n", encoding="utf-8")
        code, out = self.run_cli("promote", self.acme, note, "--into", self.personal, "--kind", "note", "--name", "retries")
        self.assertEqual(code, 1)
        self.assertFalse((self.personal / "notes/inbox.md").exists())

    # The target may be on another machine; the note waits in the outbox and is delivered there.
    def test_a_waiting_note_is_delivered_by_collect(self):
        note = self.tmp / "note.md"
        note.write_text("Renew the domain.\n", encoding="utf-8")
        self.run_cli("outbox", "add", self.acme, note, "--kind", "note", "--name", "renew")
        code, out = self.run_cli("collect", self.acme, "--into", self.personal, "--items", "renew")
        self.assertEqual(code, 0, out)
        self.assertIn("Renew the domain.", (self.personal / "notes/inbox.md").read_text(encoding="utf-8"))
        self.assertFalse((self.acme / "outbox/renew").exists())

    # The same guard as the outbox: a draft that still names the source domain never reaches another bindle.
    def test_promote_refuses_a_draft_naming_the_domain_and_writes_nothing(self):
        self.draft.write_text("Keep PRs small, like we do on widgetd.\n", encoding="utf-8")
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs")
        self.assertEqual(code, 1)
        self.assertIn("widgetd", out)
        self.assertFalse((self.personal / "memory/small-prs.md").exists())

    # The check is for ourselves: a named term is a prompt to think, and the person can decide it's fine.
    def test_a_private_term_can_be_allowed_on_purpose_but_only_that_term(self):
        self.draft.write_text("Keep PRs small, like Acme does on widgetd.\n", encoding="utf-8")
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs")
        self.assertEqual(code, 1)
        self.assertIn("--allow <term>", out)
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs", "--allow", "acme")
        self.assertEqual(code, 1)  # widgetd is still listed and not allowed
        self.assertIn("widgetd", out)
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs",
                                 "--allow", "acme", "--allow", "widgetd")
        self.assertEqual(code, 0, out)

    # A secret in git history can't be taken back, so it stays a hard stop whatever is allowed.
    def test_a_possible_secret_cannot_be_allowed(self):
        self.draft.write_text("token = ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8" + "\n", encoding="utf-8")
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "tok",
                                 "--allow", "possible secret")
        self.assertEqual(code, 1)
        self.assertIn("password manager or vault", out)
        self.assertFalse((self.personal / "memory/tok.md").exists())

    # An item's own record of allowed terms is a claim any file write can make, so collect needs the person's
    # --allow again; outbox add prints the collect command with it, so the approved item still goes through.
    def test_terms_allowed_at_approval_must_be_allowed_again_at_collect(self):
        self.draft.write_text("Keep PRs small, like Acme does.\n", encoding="utf-8")
        code, out = self.run_cli("outbox", "add", self.acme, self.draft, "--name", "small-prs", "--allow", "Acme")
        self.assertEqual(code, 0, out)
        self.assertIn("--items small-prs --allow Acme", out)
        code, out = self.run_cli("collect", self.acme, "--into", self.personal, "--items", "small-prs")
        self.assertEqual(code, 1)
        self.assertIn("--allow <term>", out)
        code, out = self.run_cli("collect", self.acme, "--into", self.personal, "--items", "small-prs", "--allow", "Acme")
        self.assertEqual(code, 0, out)
        self.assertIn("Keep PRs small, like Acme does.", out)  # the person sees exactly what crossed

    def test_promote_never_overwrites_something_in_the_target(self):
        (self.personal / "memory/small-prs.md").write_text("mine\n", encoding="utf-8")
        code, _ = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs")
        self.assertEqual(code, 1)
        self.assertEqual((self.personal / "memory/small-prs.md").read_text(encoding="utf-8"), "mine\n")

    # Improving a craft skill while using it in another domain is the natural moment; --replace allows it, on purpose only.
    def test_replace_updates_a_memory_without_a_second_index_line(self):
        self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs", "--description", "keep PRs small")
        self.draft.write_text("---\nname: small-prs\ndescription: keep PRs small\ntype: feedback\nboundary: craft\n---\nKeep PRs small and focused.\n", encoding="utf-8")
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs", "--replace")
        self.assertEqual(code, 0, out)
        self.assertIn("small and focused", (self.personal / "memory/small-prs.md").read_text(encoding="utf-8"))
        self.assertEqual((self.personal / "memory/MEMORY.md").read_text(encoding="utf-8").count("(small-prs.md)"), 1)
        self.assertEqual(bindle.git(self.personal, "status", "--porcelain"), "")
        self.assertIn("small and focused", bindle.git(self.personal, "show", "HEAD"))  # the update is its own commit

    # The index line is what decides recall, and in craft it loads every session: a replace that changes what a memory
    # says must be able to change its line too, or the index keeps advertising the old meaning.
    def test_replace_with_a_description_updates_the_index_line(self):
        self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs", "--description", "keep PRs small")
        (self.personal / "memory/MEMORY.md").write_text("- [other](other.md) — x\n" + (self.personal / "memory/MEMORY.md").read_text(encoding="utf-8"), encoding="utf-8")
        bindle.git(self.personal, "commit", "-qam", "another line")
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs", "--replace",
                                 "--description", "keep PRs tiny", "--dry-run")
        self.assertIn("+- [small-prs](small-prs.md) — keep PRs tiny", out)  # the person sees the line change before approving
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs", "--replace",
                                 "--description", "keep PRs tiny")
        self.assertEqual(code, 0, out)
        index = (self.personal / "memory/MEMORY.md").read_text(encoding="utf-8")
        self.assertEqual(index, "- [other](other.md) — x\n- [small-prs](small-prs.md) — keep PRs tiny\n")  # in place; others untouched
        self.assertEqual(bindle.git(self.personal, "status", "--porcelain"), "")

    # Fixing craft's own memory from a folder where craft is read-only is a plain request ("update that memory");
    # promotion is the reviewed, committed way to do it, so it must work within one bindle. Nothing crosses a
    # boundary, so its own private terms don't block it; a secret still does.
    def test_promote_within_one_bindle_updates_it(self):
        self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs", "--description", "keep PRs small")
        draft = self.tmp / "fix.md"
        draft.write_text("---\nname: small-prs\ndescription: x\ntype: feedback\n---\nKeep PRs small, as on widgetd.\n", encoding="utf-8")
        (self.personal / "private-terms.txt").write_text("widgetd\n", encoding="utf-8")
        code, out = self.run_cli("promote", self.personal, draft, "--into", self.personal, "--name", "small-prs", "--replace")
        self.assertEqual(code, 0, out)
        self.assertIn("widgetd", (self.personal / "memory/small-prs.md").read_text(encoding="utf-8"))
        self.assertIn("in personal", out)
        draft.write_text("aws_secret_access_key = AKIAABCDEFGHIJKLMNOP\n", encoding="utf-8")
        code, out = self.run_cli("promote", self.personal, draft, "--into", self.personal, "--name", "small-prs", "--replace")
        self.assertEqual(code, 1)
        self.assertIn("possible secret", out)

    # A file the new version of a skill dropped must not linger from the old one.
    def test_replace_swaps_a_whole_skill_folder(self):
        skill = self.tmp / "review" ; skill.mkdir()
        (skill / "SKILL.md").write_text("---\nname: review\ndescription: x\n---\nv1\n", encoding="utf-8")
        (skill / "old.md").write_text("gone in v2\n", encoding="utf-8")
        self.run_cli("promote", self.acme, skill, "--into", self.personal, "--kind", "skill", "--name", "review")
        (skill / "old.md").unlink()
        (skill / "SKILL.md").write_text("---\nname: review\ndescription: x\n---\nv2\n", encoding="utf-8")
        self.assertEqual(self.run_cli("promote", self.acme, skill, "--into", self.personal, "--kind", "skill", "--name", "review", "--replace")[0], 0)
        self.assertIn("v2", (self.personal / "skills/review/SKILL.md").read_text(encoding="utf-8"))
        self.assertFalse((self.personal / "skills/review/old.md").exists())

    # The person approves an update by seeing what changes; --dry-run gives Claude the exact diff to show.
    def test_dry_run_shows_the_diff_and_writes_nothing(self):
        self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs")
        self.draft.write_text(self.draft.read_text(encoding="utf-8").replace("Keep PRs small.", "Keep PRs tiny."), encoding="utf-8")
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("-Keep PRs small.", out)
        self.assertIn("+Keep PRs tiny.", out)
        self.assertIn("Keep PRs small.", (self.personal / "memory/small-prs.md").read_text(encoding="utf-8"))

    # The replacement still crosses the boundary, so it's checked like a first promotion.
    def test_replace_is_still_leak_checked(self):
        self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs")
        self.draft.write_text("Keep PRs small, as on widgetd.\n", encoding="utf-8")
        self.assertEqual(self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs", "--replace")[0], 1)
        self.assertNotIn("widgetd", (self.personal / "memory/small-prs.md").read_text(encoding="utf-8"))

    # Craft is read-only everywhere, so promotion must reach every part of it, not only memories, skills and commands.
    def test_a_file_reaches_any_path_in_the_target_without_an_index_line(self):
        draft = self.tmp / "file.md"
        draft.write_text("Keep PRs small.\n", encoding="utf-8")
        for path in ("memory/machines/work-mac.md", "agents/reviewer.md"):
            code, out = self.run_cli("promote", self.acme, draft, "--into", self.personal, "--kind", "file", "--name", path)
            self.assertEqual(code, 0, out)
            self.assertIn("Keep PRs small.", (self.personal / path).read_text(encoding="utf-8"))
        index = self.personal / "memory/MEMORY.md"
        self.assertNotIn("work-mac", index.read_text(encoding="utf-8") if index.exists() else "")  # linked on demand, not always loaded
        self.assertEqual(bindle.git(self.personal, "status", "--porcelain"), "")
        # rules.md comes with every bindle, so changing it is a replace, never a silent overwrite.
        draft.write_text("# rules\nKeep PRs tiny.\n", encoding="utf-8")
        self.assertEqual(self.run_cli("promote", self.acme, draft, "--into", self.personal, "--kind", "file", "--name", "rules.md")[0], 1)
        code, out = self.run_cli("promote", self.acme, draft, "--into", self.personal, "--kind", "file", "--name", "rules.md", "--replace")
        self.assertEqual(code, 0, out)
        self.assertIn("tiny", (self.personal / "rules.md").read_text(encoding="utf-8"))
        self.assertEqual(bindle.git(self.personal, "status", "--porcelain"), "")

    # Reaching any path mustn't reach bindle's own machinery: a changed hook or bindle.json would run or reconfigure
    # in every session where the bindle is on, and a path out of the folder could write anywhere.
    def test_a_file_cannot_touch_bindles_own_files_or_leave_the_target(self):
        draft = self.tmp / "x.md"
        draft.write_text("hello\n", encoding="utf-8")
        before = bindle.git(self.personal, "rev-parse", "HEAD")
        for path in ("bindle.json", "Bindle.json", "private-terms.txt", "hooks/run", "outbox/x/item.json",
                     ".git/config", ".GIT/config", "skills/x/.git/config", "./rules.md",
                     "../escape.md", "memory/../../escape.md", "/etc/x", "a\\b.md"):
            code, out = self.run_cli("promote", self.acme, draft, "--into", self.personal, "--kind", "file", "--name", path)
            self.assertEqual(code, 1, f"{path} was accepted: {out}")
        self.assertEqual(bindle.git(self.personal, "rev-parse", "HEAD"), before)
        self.assertFalse((self.tmp / "escape.md").exists())

    # A bindle carries what ~/.claude would hold, tool config included (.gitignore, an editor's settings folder),
    # so a leading dot alone mustn't stop a promotion.
    def test_a_file_can_be_a_dot_path(self):
        draft = self.tmp / "x.txt"
        draft.write_text("hello\n", encoding="utf-8")
        for path in (".gitignore", ".obsidian/app.json"):
            code, out = self.run_cli("promote", self.acme, draft, "--into", self.personal, "--kind", "file", "--name", path, "--replace")
            self.assertEqual(code, 0, out)
            self.assertEqual((self.personal / path).read_text(encoding="utf-8"), "hello\n")
        self.assertEqual(bindle.git(self.personal, "status", "--porcelain"), "")

    # Settings, the plugin manifest and MCP servers act in every session where the bindle is on, so they cross only
    # once the person has said yes to that; after that, nothing stops them.
    def test_a_file_that_acts_in_every_session_needs_an_explicit_allow(self):
        draft = self.tmp / "x.json"
        draft.write_text("{}\n", encoding="utf-8")
        for path in (".mcp.json", ".claude/settings.json"):
            base = ("promote", self.acme, draft, "--into", self.personal, "--kind", "file", "--name", path, "--replace")
            code, out = self.run_cli(*base)
            self.assertEqual(code, 1, out)
            self.assertIn(f"--allow {path}", out)
            code, out = self.run_cli(*base, "--allow", path)
            self.assertEqual(code, 0, out)
            self.assertEqual((self.personal / path).read_text(encoding="utf-8"), "{}\n")
        removal = ("promote", self.acme, "--into", self.personal, "--kind", "file", "--name", ".mcp.json", "--remove")
        self.assertEqual(self.run_cli(*removal)[0], 1)
        self.assertEqual(self.run_cli(*removal, "--allow", ".mcp.json")[0], 0)
        self.assertFalse((self.personal / ".mcp.json").exists())

    def test_a_file_is_leak_checked_like_any_draft(self):
        self.draft.write_text("Retry like widgetd does.\n", encoding="utf-8")
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--kind", "file", "--name", "rules.md", "--replace")
        self.assertEqual(code, 1)
        self.assertIn("widgetd", out)
        self.assertNotIn("widgetd", (self.personal / "rules.md").read_text(encoding="utf-8") if (self.personal / "rules.md").exists() else "")

    # Removing is a change too: a bindle read-only everywhere would otherwise keep a stale lesson loading in every session.
    def test_remove_takes_a_memory_and_its_index_line_out_in_one_commit(self):
        self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs", "--description", "keep PRs small")
        code, out = self.run_cli("promote", self.acme, "--into", self.personal, "--name", "small-prs", "--remove", "--dry-run")
        self.assertEqual(code, 0, out)
        self.assertIn("index line", out)
        self.assertTrue((self.personal / "memory/small-prs.md").exists())  # dry run changes nothing
        code, out = self.run_cli("promote", self.acme, "--into", self.personal, "--name", "small-prs", "--remove")
        self.assertEqual(code, 0, out)
        self.assertFalse((self.personal / "memory/small-prs.md").exists())
        self.assertNotIn("small-prs", (self.personal / "memory/MEMORY.md").read_text(encoding="utf-8"))  # no dangling link
        self.assertEqual(bindle.git(self.personal, "status", "--porcelain"), "")
        self.assertIn("small-prs", bindle.git(self.personal, "log", "-1", "--stat"))

    def test_remove_takes_out_a_skill_folder_or_a_file(self):
        skill = self.tmp / "review" ; skill.mkdir()
        (skill / "SKILL.md").write_text("---\nname: review\ndescription: x\n---\nv1\n", encoding="utf-8")
        self.run_cli("promote", self.acme, skill, "--into", self.personal, "--kind", "skill", "--name", "review")
        self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--kind", "file", "--name", "agents/reviewer.md")
        self.assertEqual(self.run_cli("promote", self.acme, "--into", self.personal, "--kind", "skill", "--name", "review", "--remove")[0], 0)
        self.assertEqual(self.run_cli("promote", self.acme, "--into", self.personal, "--kind", "file", "--name", "agents/reviewer.md", "--remove")[0], 0)
        self.assertFalse((self.personal / "skills/review").exists())
        self.assertFalse((self.personal / "agents/reviewer.md").exists())
        self.assertEqual(bindle.git(self.personal, "status", "--porcelain"), "")

    # A typo must not look like success, and the guard on bindle's own files holds for removal too.
    def test_remove_refuses_what_isnt_there_and_bindles_own_files(self):
        code, out = self.run_cli("promote", self.acme, "--into", self.personal, "--name", "typo", "--remove")
        self.assertEqual(code, 1)
        self.assertIn("nothing removed", out)
        self.assertEqual(self.run_cli("promote", self.acme, "--into", self.personal, "--kind", "file", "--name", "bindle.json", "--remove")[0], 1)
        self.assertTrue((self.personal / "bindle.json").exists())

    def test_promote_finds_the_target_by_name(self):
        self.run_cli("new", "craft", "--at", self.tmp / "bindles" / "craft", "--writes", "explicit")
        code, out = self.run_cli("promote", self.acme, self.draft, "--into", "craft", "--name", "small-prs")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.tmp / "bindles/craft/memory/small-prs.md").exists())

    # Every command takes a bindle the same way; a source that only worked as a path tripped up the demo walkthrough.
    def test_promote_and_the_outbox_take_the_source_by_name(self):
        name = bindle.core.load_bindle(self.acme)["name"]
        code, out = self.run_cli("promote", name, self.draft, "--into", self.personal, "--name", "small-prs")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.personal / "memory/small-prs.md").exists())
        code, out = self.run_cli("outbox", "add", name, self.draft, "--name", "tiny-prs")
        self.assertEqual(code, 0, out)
        self.assertIn(f"bindle collect {name} --into", out)  # the hint names it too

    # The leak check is the structural guard: a draft that still names the domain never enters the outbox.
    def test_a_draft_naming_the_domain_is_refused(self):
        self.draft.write_text("Keep PRs small, like we do on widgetd.\n", encoding="utf-8")
        code, out = self.add()
        self.assertEqual(code, 1)
        self.assertIn("widgetd", out)
        self.assertFalse((self.acme / "outbox/small-prs").exists())

    def test_terms_match_whole_words_case_insensitively(self):
        self.draft.write_text("Ticket ACME-123 taught us this.\n", encoding="utf-8")
        self.assertEqual(self.add()[0], 1)
        self.draft.write_text("Acmeological reasoning is fine.\n", encoding="utf-8")
        self.assertEqual(self.add()[0], 0)

    def test_a_ticket_prefix_term_matches_ticket_keys(self):
        (self.acme / "private-terms.txt").write_text("PROJ-\n", encoding="utf-8")
        self.draft.write_text("Fixed in PROJ-4512.\n", encoding="utf-8")
        self.assertEqual(self.add()[0], 1)

    def test_a_draft_that_looks_like_a_secret_is_refused(self):
        self.draft.write_text("token: abcdefghijklmnopqrstuvwxyz123456\n", encoding="utf-8")
        code, out = self.add()
        self.assertEqual(code, 1)
        self.assertIn("possible secret", out)

    # The outbox could be edited after approval; collect checks again at the moment of crossing.
    def test_collect_rechecks_an_outbox_item_edited_after_approval(self):
        self.add()
        (self.acme / "outbox/small-prs/memory.md").write_text("Edited later to mention Acme.\n", encoding="utf-8")
        code, out = self.run_cli("collect", self.acme, "--into", self.personal, "--items", "small-prs")
        self.assertEqual(code, 1)
        self.assertFalse((self.personal / "memory/small-prs.md").exists())

    # Naming the items puts them in Claude Code's permission prompt, which is the person's gate.
    def test_collect_needs_named_items_or_all(self):
        self.add()
        code, out = self.run_cli("collect", self.acme, "--into", self.personal)
        self.assertEqual(code, 1)
        self.assertIn("--items", out)

    def test_collecting_twice_moves_nothing_the_second_time(self):
        self.add()
        self.run_cli("collect", self.acme, "--into", self.personal, "--items", "small-prs")
        code, out = self.run_cli("collect", self.acme, "--into", self.personal, "--items", "small-prs")
        self.assertEqual(code, 1)  # delivered items leave the outbox, so there's nothing to deliver twice
        self.assertIn("Not in acme's outbox", out)
        lines = [l for l in (self.personal / "memory/MEMORY.md").read_text(encoding="utf-8").splitlines() if "small-prs" in l]
        self.assertEqual(len(lines), 1)

    def test_a_skill_moves_as_a_folder(self):
        skill = self.tmp / "review-checklist"
        skill.mkdir()
        (skill / "SKILL.md").write_text("---\nname: review-checklist\ndescription: x\n---\nCheck tests first.\n", encoding="utf-8")
        self.assertEqual(self.run_cli("outbox", "add", self.acme, skill, "--kind", "skill", "--name", "review-checklist")[0], 0)
        self.assertEqual(self.run_cli("collect", self.acme, "--into", self.personal, "--items", "review-checklist")[0], 0)
        self.assertIn("Check tests first.", (self.personal / "skills/review-checklist/SKILL.md").read_text(encoding="utf-8"))

    def test_never_overwrites_something_already_in_the_target(self):
        self.add()
        (self.personal / "memory/small-prs.md").write_text("mine\n", encoding="utf-8")
        code, _ = self.run_cli("collect", self.acme, "--into", self.personal, "--items", "small-prs")
        self.assertEqual(code, 1)
        self.assertEqual((self.personal / "memory/small-prs.md").read_text(encoding="utf-8"), "mine\n")


    # Replacing a skill starts by deleting the one in the target; when the draft IS that folder (an edit made in
    # place), that deleted the draft, edits and all, and then failed.
    def test_promoting_a_skill_onto_itself_is_refused_and_keeps_it(self):
        skill = self.personal / "skills" / "review"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: review\ndescription: d\n---\nAn edit in place.\n", encoding="utf-8")
        code, out = self.run_cli("promote", self.personal, skill, "--into", self.personal, "--kind", "skill", "--name", "review", "--replace")
        self.assertNotEqual(code, 0, out)
        self.assertIn("An edit in place.", (skill / "SKILL.md").read_text(encoding="utf-8"))

    # --remove relies on git history to keep what it takes out; a file that was never committed has none.
    def test_remove_refuses_an_item_git_doesnt_have(self):
        (self.personal / "memory" / "scratch.md").write_text("only here\n", encoding="utf-8")
        code, out = self.run_cli("promote", self.acme, "--into", self.personal, "--remove", "--name", "scratch")
        self.assertNotEqual(code, 0, out)
        self.assertIn("isn't committed", out)
        self.assertTrue((self.personal / "memory" / "scratch.md").exists())

    # "Not committed; commit by hand" sent people looking for a problem when there was nothing to commit.
    def test_replacing_with_exactly_whats_there_isnt_reported_as_uncommitted(self):
        promote = lambda *extra: self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs", *extra)
        self.assertEqual(promote()[0], 0)
        code, out = promote("--replace")
        self.assertEqual(code, 0, out)
        self.assertNotIn("Not committed", out)

    # An index line is found by its own link. Found by "(slug.md)" anywhere in the line, a memory whose
    # description mentions another one lost its line when that one was promoted, and again when it was removed.
    def test_a_memory_that_mentions_another_keeps_its_own_index_line(self):
        promote = lambda name, *extra: self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", name, *extra)
        self.assertEqual(promote("aa", "--description", "pairs with (bb.md)")[0], 0)
        self.assertEqual(promote("bb", "--description", "second")[0], 0)
        index = lambda: (self.personal / "memory/MEMORY.md").read_text(encoding="utf-8")
        self.assertIn("- [aa](aa.md) \u2014 pairs with (bb.md)", index())
        self.assertIn("- [bb](bb.md) \u2014 second", index())
        self.assertEqual(self.run_cli("promote", self.acme, "--into", self.personal, "--remove", "--name", "bb")[0], 0)
        self.assertIn("- [aa](aa.md) \u2014 pairs with (bb.md)", index())
        self.assertNotIn("[bb]", index())

    # The description becomes a line in the target's memory index, so it leaves the domain like the draft does: a
    # line break would add lines of its own to the index, and a key in it would be committed and pushed.
    def test_a_description_is_one_line_and_checked_for_secrets(self):
        for description, said in (("first\n- [x](x.md) \u2014 smuggled", "one line"), ("token = abcdefghijklmnop1234", "possible secret")):
            code, out = self.run_cli("promote", self.acme, self.draft, "--into", self.personal, "--name", "small-prs", "--description", description)
            self.assertNotEqual(code, 0, out)
            self.assertIn(said, out)
        self.assertFalse((self.personal / "memory/small-prs.md").exists())


class PromotionPushTest(BindleTest):
    """A promotion is a deliberate, reviewed change, so it's pushed at once when the target has sync on. Before
    0.43, it waited for a later session (the next start for craft, a session where the target is writable for any
    other), and until then other machines didn't have what the person had just approved."""

    def setUp(self):
        super().setUp()
        self.acme = self.make_bindle("acme")
        self.draft = self.tmp / "draft.md"
        self.draft.write_text("---\nname: small-prs\ndescription: keep PRs small\ntype: feedback\n---\nKeep PRs small.\n", encoding="utf-8")

    def target(self, name, *flags):
        root = self.tmp / f"bindle-{name}"
        code, out = self.run_cli("new", name, "--at", root, *flags)
        self.assertEqual(code, 0, out)
        self.remote = self.tmp / f"{name}.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(root), str(self.remote)], check=True)
        bindle.git(root, "remote", "add", "origin", str(self.remote))
        bindle.git(root, "push", "-q", "-u", "origin", "HEAD")
        return root

    def promote(self, target, *extra):
        return self.run_cli("promote", self.acme, self.draft, "--into", target, "--name", "small-prs", *extra)

    def on_remote(self, target):
        return bindle.git(self.remote, "rev-parse", "HEAD") == bindle.git(target, "rev-parse", "HEAD")

    def test_a_promotion_into_craft_reaches_the_remote_at_once(self):
        craft = self.target("craft", "--sync", "--writes", "explicit")
        code, out = self.promote(craft)
        self.assertEqual(code, 0, out)
        self.assertIn("Pushed craft", out)
        self.assertTrue(self.on_remote(craft))

    # Not only craft: a promotion into another domain's bindle used to wait for a session where that bindle is writable.
    def test_a_promotion_into_any_bindle_with_sync_on_is_pushed(self):
        personal = self.target("personal", "--sync")
        self.assertIn("Pushed personal", self.promote(personal)[1])
        self.assertTrue(self.on_remote(personal))

    def test_removing_an_item_is_pushed_too(self):
        craft = self.target("craft", "--sync", "--writes", "explicit")
        self.promote(craft)
        code, out = self.run_cli("promote", self.acme, "--into", craft, "--name", "small-prs", "--remove")
        self.assertEqual(code, 0, out)
        self.assertIn("Pushed craft", out)
        self.assertTrue(self.on_remote(craft))

    # Sync off means the person pushes this bindle themselves; a promotion must not start doing it for them.
    def test_a_bindle_with_sync_off_is_left_for_the_person_to_push(self):
        personal = self.target("personal")
        code, out = self.promote(personal)
        self.assertEqual(code, 0, out)
        self.assertFalse(self.on_remote(personal))
        self.assertIn(f"git -C {bindle.core.quote(str(personal))} push", out)

    # Offline, or a remote that's gone: the promotion is still made and committed, and the person is told it
    # hasn't left this machine and how to push it.
    def test_a_push_that_fails_keeps_the_promotion_and_says_so(self):
        craft = self.target("craft", "--sync", "--writes", "explicit")
        bindle.git(craft, "remote", "set-url", "origin", str(self.tmp / "gone.git"))
        code, out = self.promote(craft)
        self.assertEqual(code, 0, out)
        self.assertIn("craft not pushed", out)
        self.assertIn("Keep PRs small.", (craft / "memory/small-prs.md").read_text(encoding="utf-8"))
        self.assertEqual(bindle.git(craft, "status", "--porcelain"), "")

    def test_a_dry_run_pushes_nothing(self):
        craft = self.target("craft", "--sync", "--writes", "explicit")
        (craft / "rules.md").write_text("By hand.\n", encoding="utf-8")
        bindle.git(craft, "commit", "-qam", "by hand")
        self.promote(craft, "--dry-run")
        self.assertFalse(self.on_remote(craft))


class TermsTest(BindleTest):
    def make_domain(self):
        """~/acme with one project repo whose remote and commits name the domain, and its .bindle."""
        domain = self.folder("acme")
        repo = domain / "acme-web"
        repo.mkdir()
        bindle.git(repo, "init", "-q")
        bindle.git(repo, "remote", "add", "origin", "git@github.com:acme-co/acme-web.git")
        for msg in ("ACME-12 fix login", "ACME-13 more", "WIP-1 once"):
            bindle.git(repo, "commit", "-q", "--allow-empty", "-m", msg)
        self.run_cli("new", "acme", "--at", domain / ".bindle")
        return domain

    # A new person doesn't know what to list; the names their own repos use are the likeliest leaks.
    def test_suggests_names_the_domain_folder_and_its_repos_reveal(self):
        domain = self.make_domain()
        code, out = self.run_cli("terms", domain / ".bindle")
        self.assertEqual(code, 0, out)
        for term in ("acme ", "acme-web", "acme-co", "ACME-"):
            self.assertIn(term, out)
        self.assertNotIn("WIP-", out)  # seen once: more likely noise than a ticket system

    # Suggesting what's already listed would bury the new candidates.
    def test_leaves_out_terms_already_listed(self):
        domain = self.make_domain()
        with open(domain / ".bindle" / "private-terms.txt", "a", encoding="utf-8") as t:
            t.write("ACME-WEB\nacme-\n")
        out = self.run_cli("terms", domain / ".bindle")[1]
        terms = [line.split()[0] for line in out.splitlines() if line.startswith("  ")]
        self.assertEqual(sorted(terms), ["acme", "acme-co"])

    # It suggests; the person decides. Writing the file would put generic words in the leak check unasked.
    def test_never_writes_the_file(self):
        domain = self.make_domain()
        before = (domain / ".bindle" / "private-terms.txt").read_text(encoding="utf-8")
        self.run_cli("terms", domain / ".bindle")
        self.assertEqual((domain / ".bindle" / "private-terms.txt").read_text(encoding="utf-8"), before)


class LeaksTest(BindleTest):
    """Nothing checks a memory at write time (a guardrail, not enforcement), so an occasional audit finds a
    domain's terms that reached another bindle anyway."""

    def setUp(self):
        super().setUp()
        self.acme = self.make_bindle("acme")
        self.personal = self.make_bindle("personal")
        (self.acme / "private-terms.txt").write_text("# terms\nAcme\nACME-\n", encoding="utf-8")
        (self.acme / "memory" / "deploys.md").write_text("Acme deploys on Fridays.\n", encoding="utf-8")

    # A session in personal with acme's code open saved acme's specifics; the audit has to say where.
    def test_finds_a_domains_term_in_another_bindle_by_file_and_line(self):
        (self.personal / "memory" / "envs.md").write_text("# Envs\nSee ACME-123 for the secret-sauce queue.\n", encoding="utf-8")
        code, out = self.run_cli("leaks")
        self.assertEqual(code, 0, out)
        self.assertIn("personal: memory/envs.md:2  ACME-", out)
        # Printing the line would carry acme's content into the session running the audit.
        self.assertNotIn("secret-sauce", out)

    # A domain's own files are where its terms belong; reporting them would bury real leaks.
    def test_a_bindles_own_terms_in_its_own_files_are_not_hits(self):
        code, out = self.run_cli("leaks")
        self.assertIn("acme's private terms: none found in personal.", out)
        self.assertNotIn("deploys.md", out)

    # A file named after the domain leaks it even when its text doesn't.
    def test_a_term_in_a_file_name_is_a_hit(self):
        (self.personal / "notes" / "acme-envs.md").write_text("queues\n", encoding="utf-8")
        self.assertIn("personal: notes/acme-envs.md (file name)  Acme", self.run_cli("leaks")[1])

    # A personal bindle lists an employer's names so promotion never carries them out of it. Whose name it is
    # isn't clear then: listing every hit buried the rest under the employer's own files (found on a real
    # machine), and skipping them hid the employer's names in personal. So they're counted per bindle.
    def test_a_term_two_bindles_list_is_counted_not_listed(self):
        (self.personal / "private-terms.txt").write_text("acme\nACME\n", encoding="utf-8")  # two spellings, one name
        (self.personal / "memory" / "x.md").write_text("Acme came up.\nAnd Acme again.\n", encoding="utf-8")
        out = self.run_cli("leaks")[1]
        self.assertNotIn("personal: memory/x.md:1", out)
        self.assertIn("Acme (listed by acme, personal): acme:", out)
        self.assertIn("; personal: 2 line(s) in 1 file(s)", out)

    # "PROJ" in one list and the ticket prefix "PROJ-" in another are the same name.
    def test_a_ticket_prefix_and_its_bare_name_are_one_shared_term(self):
        (self.personal / "private-terms.txt").write_text("acme-\n", encoding="utf-8")
        (self.personal / "memory" / "x.md").write_text("See ACME-12.\n", encoding="utf-8")
        self.assertIn("listed by acme, personal", self.run_cli("leaks")[1])

    # Ignored files (machine-local settings) never leave the machine, so they can't leak a domain anywhere.
    def test_ignored_files_are_skipped(self):
        (self.personal / ".gitignore").write_text("local.txt\n", encoding="utf-8")
        (self.personal / "local.txt").write_text("Acme paths\n", encoding="utf-8")
        self.assertNotIn("local.txt", self.run_cli("leaks")[1])

    # Without terms the audit can't see a bindle's leaks; saying so keeps a clean report from reading as safe.
    def test_names_the_bindles_it_could_not_check(self):
        self.assertIn("No private terms listed for personal", self.run_cli("leaks")[1])


if __name__ == "__main__":
    unittest.main()
